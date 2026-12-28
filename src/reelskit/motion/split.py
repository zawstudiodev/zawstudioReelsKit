"""Splits one animated film into parts that several computers draw, and checks that the parts fit together."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from reelskit.motion.render import CHUNK_FRAMES
from reelskit.schema import build, read_object

DESCRIPTIONS = "part-*-of-*.json"
_CHOICE = re.compile(r"(\d{1,4})/(\d{1,4})")


@dataclass(frozen=True, slots=True)
class Description:
    """What one saved part is made of. ``state`` is the same only for the same project, settings and kit."""

    project: str
    part: int
    parts: int
    first_frame: int
    frames: int
    total_frames: int
    state: str
    browser: str
    fps: int
    size: str
    quality: str
    ratio: str
    codec: str
    file: str
    sha256: str


def parse_part(text: str) -> tuple[int, int]:
    """Read ``2/5``: the second of five parts."""
    match = _CHOICE.fullmatch(text)
    part, parts = (int(match[1]), int(match[2])) if match else (0, 0)
    if not 1 <= part <= parts:
        raise ValueError(f"a part is written as number/count, such as 2/5, not '{text}'")
    return part, parts


def part_frames(total: int, part: int, parts: int) -> range:
    """Return the frames of one part. Borders stay on the borders of the segments of a render of the whole film."""
    segments = -(-total // CHUNK_FRAMES)
    if parts > segments:
        raise ValueError(f"the film is too short for {parts} parts, use {segments} or fewer")
    start, stop = (segments * number // parts * CHUNK_FRAMES for number in (part - 1, part))
    return range(start, min(stop, total))


def stem(part: int, parts: int) -> str:
    return f"part-{part}-of-{parts}"


def digest(file: Path) -> str:
    with file.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def save(folder: Path, description: Description) -> Path:
    target = folder / f"{stem(description.part, description.parts)}.json"
    target.write_text(json.dumps(asdict(description), indent=2) + "\n", encoding="utf-8")
    return target


def collect(folder: Path, any_browser: bool = False) -> list[Description]:
    """Return every part of one film in order. Raise when one is missing, damaged or made differently."""
    found = [build(Description, read_object(path), path.name) for path in sorted(folder.glob(DESCRIPTIONS))]
    if not found:
        raise FileNotFoundError(f"no parts in {folder}, render them with reels render --part 1/5")
    first = found[0]
    same = ("project", "parts", "total_frames", "state", "fps", "size", "quality", "ratio", "codec")
    if differs := [name for name in same if any(getattr(part, name) != getattr(first, name) for part in found)]:
        reason = f"they differ in {', '.join(differs)}"
        raise ValueError(f"the parts do not come from the same project version and settings: {reason}")
    numbers = sorted(part.part for part in found)
    if len(set(numbers)) != len(numbers):
        raise ValueError("two files describe the same part, remove one")
    if missing := [number for number in range(1, first.parts + 1) if number not in numbers]:
        names = ", ".join(f"{number}/{first.parts}" for number in missing)
        raise ValueError(f"missing parts: {names}")
    browsers = sorted({part.browser for part in found})
    if len(browsers) > 1 and not any_browser:
        advice = "render them with one version, or add --allow-browser-mix"
        raise ValueError(f"the parts come from different browser versions ({', '.join(browsers)}), {advice}")
    ordered = sorted(found, key=lambda part: part.part)
    _require_files(folder, ordered)
    return ordered


def _require_files(folder: Path, parts: Sequence[Description]) -> None:
    for part in parts:
        name = f"{stem(part.part, part.parts)}.mp4"
        if part.file != name or part.frames != len(part_frames(part.total_frames, part.part, part.parts)):
            raise ValueError(f"the description of part {part.part}/{part.parts} is not valid")
        if not (folder / name).is_file():
            raise FileNotFoundError(f"missing part {part.part}/{part.parts}: there is no file {name} in {folder}")
        if digest(folder / name) != part.sha256:
            raise ValueError(f"{name} is damaged or was changed, render part {part.part}/{part.parts} again")
