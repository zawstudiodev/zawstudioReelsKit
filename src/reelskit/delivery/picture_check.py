"""Find black, frozen and silent parts in a finished film."""

from __future__ import annotations

import re
import subprocess
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from reelskit.schema import build
from reelskit.standards import MAX_BLACK_S, MAX_FROZEN_S, MAX_SILENT_S

BLACK, FROZEN, SILENT = "black", "frozen", "silent"
TITLES = {BLACK: "black picture", FROZEN: "frozen picture", SILENT: "silence"}
CHECK_WIDTH = 270
BLACK_LEVEL = 0.02
BLOCK_CHANGE = 64 * 6
WIDE_CHANGE = 64 * 3
SILENCE_DB = -60
TOLERANCE_S = 0.2
_KINDS = {"black": BLACK, "freeze": FROZEN, "silence": SILENT}
_FILTER_LINE = re.compile(r"^\[(?:black|freeze|silence)detect @ .*", re.MULTILINE)
_MARK = re.compile(r"(black|freeze|silence)_(start|end): ?(\S+)")
_LENGTH = re.compile(r"^  Duration: (\d+):(\d+):([\d.]+)", re.MULTILINE)


@dataclass(frozen=True, slots=True)
class Part:
    """Part of a film between two moments, in seconds."""

    kind: str
    start: float
    end: float

    def __post_init__(self) -> None:
        if self.kind not in TITLES:
            raise ValueError(f"kind must be one of: {', '.join(TITLES)}")
        if not 0 <= self.start < self.end:
            raise ValueError("start must be 0 or more and lower than end")

    def __str__(self) -> str:
        return f"{TITLES[self.kind]} from {self.start:.1f} s to {self.end:.1f} s"


@dataclass(frozen=True, slots=True)
class _Allowance:
    allowed_parts: tuple[Part, ...]


def allowed_parts(config: Mapping[str, Any]) -> tuple[Part, ...]:
    """Read the parts that ``reel.json`` allows."""
    return build(_Allowance, {"allowed_parts": config.get("allowed_parts", [])}, "reel.json").allowed_parts


def _analyse(film: Path) -> str:
    """Return the log of the three filters for a small copy of the picture and for the sound.

    ``freezedetect`` compares the mean of whole pictures, and there the noise of a keyframe is larger than a small
    moving detail. So ``mpdecimate``, which compares blocks of 8 x 8 pixels, first drops every frame that stands still,
    ``fps`` repeats the last moving one in its place, and ``freezedetect`` only looks for equal frames. A frame moves
    when one block changes by 6 of 256 levels on average, or a third of the blocks by 3.
    """
    black = f"blackdetect=d={MAX_BLACK_S}:pic_th=1:pix_th={BLACK_LEVEL}"
    frozen = f"mpdecimate=hi={BLOCK_CHANGE}:lo={WIDE_CHANGE},fps=10,freezedetect=n=0:d={MAX_FROZEN_S}"
    picture = f"scale={CHECK_WIDTH}:-2:flags=area,{black},{frozen}"
    sound = f"silencedetect=n={SILENCE_DB}dB:d={MAX_SILENT_S}"
    command = ["ffmpeg", "-hide_banner", "-nostats", "-i", str(film), "-vf", picture, "-af", sound, "-f", "null", "-"]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {result.stderr.strip()[-400:]}")
    return result.stderr


def _length(log: str) -> float:
    match = _LENGTH.search(log)
    if match is None:
        raise RuntimeError("ffmpeg printed no film length")
    hours, minutes, seconds = map(float, match.groups())
    return hours * 3600 + minutes * 60 + seconds


def parse_parts(log: str) -> list[Part]:
    """Read the parts to a tenth of a second. ffmpeg prints no end for a picture that is frozen until the film ends."""
    length = _length(log)
    starts: dict[str, float] = {}
    spans: list[tuple[str, float, float]] = []
    for name, edge, value in _MARK.findall("\n".join(_FILTER_LINE.findall(log))):
        if edge == "start":
            starts[name] = max(float(value), 0)
        else:
            spans.append((name, starts.pop(name), min(float(value), length)))
    spans += [(name, start, length) for name, start in starts.items()]
    parts = [Part(_KINDS[name], round(start, 1), round(end, 1)) for name, start, end in spans]
    return sorted(parts, key=lambda part: part.start)


def _covered(part: Part, others: Iterable[Part]) -> bool:
    """Tell whether other parts of the same kind, taken together, cover this one."""
    reached = part.start
    for other in sorted(others, key=lambda item: item.start):
        if other.kind == part.kind and other.start <= reached + TOLERANCE_S:
            reached = max(reached, other.end)
    return part.end <= reached + TOLERANCE_S


def unexpected_parts(film: Path, allowed: Iterable[Part]) -> list[Part]:
    """Find the parts that nobody allowed. A black picture is frozen too, so it is reported only as black."""
    found = parse_parts(_analyse(film))
    known = [*allowed, *(Part(FROZEN, part.start, part.end) for part in found if part.kind == BLACK)]
    return [part for part in found if not _covered(part, known)]
