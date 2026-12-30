"""Light copies of large clips for previews. The final film is always made from the clips themselves."""

from __future__ import annotations

import subprocess
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from reelskit.delivery.output import replacing
from reelskit.delivery.video_input import video_input
from reelskit.film.clip_chain import to_bt709
from reelskit.film.clips import Part, Source, read_source
from reelskit.project.assets import sha256_file
from reelskit.standards import PROXY_CRF, PROXY_SHORT_SIDE

CACHE = Path("work/.cache/proxies")


def is_heavy(source: Source) -> bool:
    """Tell whether a light copy helps. A clip whose colors the film still converts is read as it is."""
    return min(source.size) > PROXY_SHORT_SIDE and not to_bt709(source)


def _make(file: Path, out: Path) -> None:
    short = PROXY_SHORT_SIDE
    scale = f"scale='if(gt(iw,ih),-2,{short})':'if(gt(iw,ih),{short},-2)'"
    command = ["ffmpeg", "-y", "-v", "error", *video_input(file), "-map", "0:V:0", "-map", "0:a:0?"]
    command += ["-vf", scale, "-fps_mode", "passthrough", "-pix_fmt", "yuv420p"]
    command += ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(PROXY_CRF), "-c:a", "aac", "-b:a", "192k"]
    with replacing(out) as target:
        result = subprocess.run([*command, str(target)], capture_output=True, text=True, errors="replace", check=False)
        if result.returncode != 0:
            raise RuntimeError(f"ffmpeg failed: {result.stderr[-400:]}")


def light_copy(source: Source, root: Path) -> Source:
    """Return the light copy of a video, made now unless the cache has one for the same content."""
    out = (root / CACHE / f"{sha256_file(source.file)}-{PROXY_SHORT_SIDE}.mp4").resolve()
    if not out.is_file():
        _make(source.file, out)
    return read_source(out)


def lightened(parts: Sequence[Part], root: Path) -> list[Part]:
    """Let the parts of large clips read light copies. Points that count pixels of the video move with the size."""
    copies: dict[Path, Source] = {}
    found: list[Part] = []
    for part in parts:
        source = part.source
        if not is_heavy(source):
            found.append(part)
            continue
        if source.file not in copies:
            copies[source.file] = light_copy(source, root)
        copy = copies[source.file]
        across, down = (new / old for new, old in zip(copy.upright_size, source.upright_size, strict=True))
        points = tuple(replace(point, x=point.x * across, y=point.y * down) for point in part.points)
        found.append(replace(part, source=copy, points=points))
    return found
