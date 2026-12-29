"""The cut list ``data/cuts.json``: the parts of the recordings that a clip keeps, in their order.

Every command that makes or changes a cut list uses this module, so the format has one place.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import chain
from pathlib import Path
from typing import Any

from reelskit.project.assets import find_record, safe_relative_path
from reelskit.project.backup import write_file
from reelskit.schema import build, read_object
from reelskit.sound.fillers import REASONS
from reelskit.standards import (
    CUT_FLIPS,
    CUT_ROTATIONS,
    MARK_SHORTEST_S,
    MAX_CUT_SPEED,
    MAX_CUT_VOLUME_DB,
    MIN_CUT_SPEED,
    MIN_CUT_VOLUME_DB,
)

FILE_NAME = "cuts.json"
CLIP_NAME = "cut-01.mp4"
TIME_DIGITS = 3
EXAMPLE = '{"cuts": [{"file": "video/talk.mp4", "from": 0, "to": 4.5}]}'


@dataclass(frozen=True, slots=True)
class Cut:
    """One part of a recording. ``from_`` and ``to`` are seconds from its start, ``volume`` is in dB,
    ``rotate`` turns it clockwise in degrees before ``flip`` mirrors it, ``note`` is for the reader."""

    file: str
    from_: float
    to: float
    speed: float = 1.0
    note: str = ""
    volume: float = 0.0
    rotate: int = 0
    flip: str = ""

    def __post_init__(self) -> None:
        if not _is_inside(self.file):
            raise ValueError(f"file must be a path in the project, for example video/talk.mp4, not '{self.file}'")
        if self.from_ < 0:
            raise ValueError(f"from must be 0 or more, not {self.from_:g}")
        if self.to <= self.from_:
            raise ValueError(f"to must be after from ({self.from_:g} s), not {self.to:g}")
        if not MIN_CUT_SPEED <= self.speed <= MAX_CUT_SPEED:
            raise ValueError(f"speed must be from {MIN_CUT_SPEED:g} to {MAX_CUT_SPEED:g}, not {self.speed:g}")
        if not MIN_CUT_VOLUME_DB <= self.volume <= MAX_CUT_VOLUME_DB:
            limits = f"{MIN_CUT_VOLUME_DB:g} to {MAX_CUT_VOLUME_DB:g}"
            raise ValueError(f"volume must be from {limits} dB, not {self.volume:g}")
        if self.rotate and self.rotate not in CUT_ROTATIONS:
            raise ValueError(f"rotate must be {', '.join(map(str, CUT_ROTATIONS))} or left out, not {self.rotate}")
        if self.flip and self.flip not in CUT_FLIPS:
            raise ValueError(f"flip must be {' or '.join(CUT_FLIPS)}, not '{self.flip}'")

    def to_dict(self) -> dict[str, Any]:
        """Return the fields for the file. An empty note and settings that are not used are left out."""
        from_, to, speed = map(_plain, (self.from_, self.to, self.speed))
        fields: dict[str, Any] = {"file": self.file.replace("\\", "/"), "from": from_, "to": to}
        if speed != 1:
            fields["speed"] = speed
        if self.volume:
            fields["volume"] = _plain(self.volume)
        if self.rotate:
            fields["rotate"] = self.rotate
        if self.flip:
            fields["flip"] = self.flip
        return fields | {"note": self.note} if self.note else fields


@dataclass(frozen=True, slots=True)
class Mark:
    """A moment that a person may cut out. It stays in the clip until ``remove`` is true."""

    file: str
    from_: float
    to: float
    reason: str
    text: str = ""
    remove: bool = False

    def __post_init__(self) -> None:
        if self.reason not in REASONS:
            raise ValueError(f"reason must be {' or '.join(REASONS)}, not '{self.reason}'")
        if not 0 <= self.from_ < self.to:
            raise ValueError(f"to must be after from, and from 0 or more, not {self.from_:g} and {self.to:g}")

    def to_dict(self) -> dict[str, Any]:
        fields = {"file": self.file.replace("\\", "/"), "from": _plain(self.from_), "to": _plain(self.to)}
        return fields | {"reason": self.reason, "text": self.text, "remove": self.remove}


@dataclass(frozen=True, slots=True)
class CutList:
    cuts: tuple[Cut, ...]
    marks: tuple[Mark, ...] = ()

    def __post_init__(self) -> None:
        if not self.cuts:
            raise ValueError("cuts is empty, add at least one part of a recording")


def _plain(number: float) -> float:
    """Write a whole number as ``2`` and not as ``2.0``, so that a list that was only read stays the same."""
    return int(number) if number == int(number) else number


def _is_inside(file: str) -> bool:
    try:
        return bool(safe_relative_path(file).parts)
    except ValueError:
        return False


def path_of(project_dir: Path) -> Path:
    return project_dir / "data" / FILE_NAME


def clip_of(project_dir: Path) -> Path:
    """Return the clip that `reels cut` makes from the list."""
    return project_dir / "video" / CLIP_NAME


def read_list(project_dir: Path) -> CutList:
    """Read the file as it is written, with the confirmed marks not yet cut out."""
    path = path_of(project_dir)
    if not path.is_file():
        raise FileNotFoundError(f"no {path}, write there which parts of a recording stay, for example {EXAMPLE}")
    return build(CutList, read_object(path), path.name)


def load(project_dir: Path) -> tuple[Cut, ...]:
    """Return the parts of the clip: the list without the marks that a person confirmed."""
    written = read_list(project_dir)
    spans: dict[str, list[tuple[float, float]]] = {}
    for mark in written.marks:
        if mark.remove:
            spans.setdefault(mark.file, []).append((mark.from_, mark.to))
    if not spans:
        return written.cuts
    if kept := take_out(written.cuts, spans, MARK_SHORTEST_S):
        return tuple(kept)
    raise ValueError(f"the confirmed marks in {FILE_NAME} take out every part, so nothing would stay")


def _lines(items: Iterable[Cut | Mark]) -> str:
    return ",\n".join(f"    {json.dumps(item.to_dict(), ensure_ascii=False)}" for item in items)


def to_text(cuts: Iterable[Cut], marks: Sequence[Mark] = ()) -> str:
    """Return the content of the file with one part in each line, so that a person can compare and change them."""
    marked = f',\n  "marks": [\n{_lines(marks)}\n  ]' if marks else ""
    return f'{{\n  "cuts": [\n{_lines(cuts)}\n  ]{marked}\n}}\n'


def _marks_of(project_dir: Path) -> tuple[Mark, ...]:
    try:
        return read_list(project_dir).marks
    except (FileNotFoundError, ValueError):
        return ()


def save(project_dir: Path, cuts: Sequence[Cut], marks: Sequence[Mark] | None = None) -> Path | None:
    """Write a list with times in milliseconds and return the copy of the old one, when there was another.

    Without ``marks`` those of the old list stay.
    """
    rounded = [replace(cut, from_=round(cut.from_, TIME_DIGITS), to=round(cut.to, TIME_DIGITS)) for cut in cuts]
    text = to_text(CutList(tuple(rounded)).cuts, _marks_of(project_dir) if marks is None else marks)
    return write_file(path_of(project_dir), text.encode())


def _without(cut: Cut, start: float, end: float) -> list[Cut]:
    sides = (cut.from_, min(cut.to, start)), (max(cut.from_, end), cut.to)
    return [replace(cut, from_=first, to=last) for first, last in sides if last > first]


def take_out(cuts: Iterable[Cut], spans: Mapping[str, Sequence[tuple[float, float]]], shortest: float) -> list[Cut]:
    """Remove moments of recordings, named by ``file`` and in seconds, from every part that shows them.

    What is left of a part and lasts ``shortest`` seconds or less goes too, because nobody could follow it.
    """
    kept: list[Cut] = []
    for cut in cuts:
        rest = [cut]
        for start, end in spans.get(cut.file, ()):
            rest = [side for part in rest for side in _without(part, start, end)]
        kept += rest if rest == [cut] else [part for part in rest if part.to - part.from_ > shortest]
    return kept


def recording_of(project_dir: Path, file: str) -> Path | None:
    """Find a recording from the folder of the project, or else from the folder where reels runs."""
    name = safe_relative_path(file)
    return next((path for folder in (project_dir, Path()) if (path := folder / name).is_file()), None)


def _place_of(project_dir: Path, file: str) -> Path:
    """Return the path of a recording. A deleted one lies where a manifest still knows it, or where its folder is."""
    if found := recording_of(project_dir, file):
        return found
    name, folders = safe_relative_path(file), (project_dir, Path())
    known = (folder / name for folder in folders if find_record(Path.cwd(), folder / name))
    likely = (folder / name for folder in folders if (folder / name.parts[0]).is_dir())
    return next(chain(known, likely), project_dir / name)


def sources(clip: Path) -> list[Path]:
    """Return the recordings behind the clip of a cut list, or the file itself when it is another video.

    A deleted recording stays in the answer, because the clip still shows it and its license still counts.
    """
    project_dir = clip.parent.parent
    if clip != clip_of(project_dir) or not path_of(project_dir).is_file():
        return [clip]
    try:
        files = dict.fromkeys(cut.file for cut in load(project_dir))
    except ValueError:
        return [clip]
    return [_place_of(project_dir, file) for file in files]
