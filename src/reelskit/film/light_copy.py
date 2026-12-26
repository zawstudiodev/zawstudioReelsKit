"""Previews read a heavy clip from a light copy, which is made once. The final film always reads the clip itself.

A copy keeps the time stamps, the colors and the depth of its clip, so every later step works the same with both.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from contextlib import suppress
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from reelskit.delivery.output import replacing
from reelskit.delivery.profiles import Quality
from reelskit.delivery.timing import Span
from reelskit.delivery.video_input import video_input
from reelskit.film.stabilize import Runner
from reelskit.project.assets import sha256_file
from reelskit.standards import LIGHT_COPY_LINES

CACHE = Path("work/.cache/proxies")
STEP_S = 10
MARGIN_S = 1
KEY_FRAME_EVERY = 15

type Window = tuple[int, int]


@dataclass(frozen=True, slots=True)
class Used:
    """The part of a clip that a film shows, in seconds after the start of the file.

    ``lines`` is the short side of the picture, and ``file_start`` the time stamp where the file starts.
    """

    clip: Path
    lines: int
    file_start: float
    first: float
    last: float

    @property
    def is_heavy(self) -> bool:
        return self.lines > LIGHT_COPY_LINES

    @property
    def shrinking(self) -> float:
        return LIGHT_COPY_LINES / self.lines

    @property
    def window(self) -> Window:
        """The seconds that a copy needs. They are rounded, so a small change of the film finds the same copy.

        A film rarely shows a long recording as a whole, so the rest of the file is left out.
        """
        begin = math.floor(max(0, self.first - MARGIN_S) / STEP_S) * STEP_S
        return begin, math.ceil((self.last + MARGIN_S) / STEP_S) * STEP_S


def is_preview(quality: Quality, span: Span | None) -> bool:
    """Tell a preview from the final film, which is whole and has at least the standard quality."""
    return span is not None or quality.name == "draft"


def seek(second: float) -> list[str]:
    """Return the arguments that open a file at a time stamp, which is the same in a clip and in its light copy."""
    return ["-noaccurate_seek", "-seek_timestamp", "1", "-ss", f"{second:.6f}"]


def _checksum(clip: Path, folder: Path) -> str:
    """Return the SHA-256 of a clip. A large file is read again only when its path, size or time has changed."""
    state = clip.stat()
    key = repr((str(clip), state.st_size, state.st_mtime_ns))
    known = folder / f"{sha256(key.encode()).hexdigest()[:32]}.sha256"
    if known.is_file() and (text := known.read_text(encoding="ascii")):
        return text
    checksum = sha256_file(clip)
    with replacing(known) as target:
        target.write_text(checksum, encoding="ascii")
    return checksum


def _saved(checksum: str, folder: Path, window: Window) -> Path | None:
    """Return a copy that has at least these seconds of the clip."""
    for file in folder.glob(f"{checksum}-*-*.mkv"):
        first, last = map(int, file.stem.split("-")[1:])
        if first <= window[0] and window[1] <= last:
            return file
    return None


def _joined(windows: Iterable[Window]) -> list[Window]:
    """Join the windows that touch, so a clip with many cuts is read once and not again for every scene."""
    joined: list[Window] = []
    for begin, end in sorted(windows):
        if joined and begin <= joined[-1][1]:
            begin, last = joined.pop()
            end = max(end, last)
        joined.append((begin, end))
    return joined


def _arguments(used: Used, window: Window) -> list[str]:
    """Keep every picture at its time stamp. A copy has many key frames, so a film can start anywhere in it."""
    begin, end = window
    size = f"w='if(gt(iw,ih),-2,{LIGHT_COPY_LINES})':h='if(gt(iw,ih),{LIGHT_COPY_LINES},-2)'"
    filters = f"trim=end={used.file_start + end:.6f},scale={size}:flags=area,format=yuv420p|yuv420p10le"
    return [
        *("-copyts", *(seek(used.file_start + begin) if begin else ()), *video_input(used.clip)),
        *("-map", "0:V:0", "-vf", filters, "-fps_mode", "passthrough"),
        *("-c:v", "libx264", "-preset", "veryfast", "-tune", "fastdecode", "-crf", "18"),
        *("-g", str(KEY_FRAME_EVERY), "-bf", "0"),
    ]


def _copies(parts: Sequence[Used], folder: Path, run: Runner) -> dict[Used, Path]:
    """Return the copies for all used parts of one clip, and make the missing ones first."""
    checksum = _checksum(parts[0].clip, folder)
    missing = [part.window for part in parts if _saved(checksum, folder, part.window) is None]
    for window in _joined(missing):
        with replacing(folder / f"{checksum}-{window[0]}-{window[1]}.mkv") as target:
            run([*_arguments(parts[0], window), str(target)], target.parent)
    found = ((part, _saved(checksum, folder, part.window)) for part in parts)
    return {part: copy for part, copy in found if copy}


def light_copies(used: Iterable[Used], root: Path, run: Runner) -> dict[Used, Path]:
    """Return the light copy for each used part of a heavy clip.

    A part without a copy is read from the clip itself. This is so for a clip that is light already, and for a copy
    that cannot be made, because that must not stop a preview.
    """
    clips: dict[Path, list[Used]] = {}
    for part in used:
        if part.is_heavy:
            clips.setdefault(part.clip, []).append(part)
    copies: dict[Used, Path] = {}
    for parts in clips.values():
        with suppress(OSError, RuntimeError):
            copies |= _copies(parts, (root / CACHE).resolve(), run)
    return copies
