"""The script of a project with the planned time of each part, for the teleprompter."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from reelskit.delivery.settings import engine_file
from reelskit.film import spec as film
from reelskit.project import captions, params
from reelskit.schema import SpecError
from reelskit.standards import STORYBOARD_TOLERANCE_S

BRIEF = "brief.md"
CAPTION_GROUP_S = 1.5
_TEXT_COLUMNS = ("script", "voice-over", "voiceover", "spoken", "on-screen text", "text")
_TIME = r"(?:(\d+):)?(\d+(?:[.,]\d+)?)\s*s?"
_RANGE = re.compile(rf"^{_TIME}\s*(?:-|\u2013|\u2014|to)\s*{_TIME}$")
_MARKS = re.compile(r"\*\*|__|`|<br\s*/?>")


@dataclass(frozen=True, slots=True)
class Part:
    """A scene, or captions said together. ``start`` and ``end`` are seconds of the film."""

    start: float
    end: float
    text: str


@dataclass(frozen=True, slots=True)
class Script:
    """``kind`` names one part, ``source`` the file that the times come from."""

    kind: str
    source: str
    duration: float
    parts: tuple[Part, ...]
    note: str = ""


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def _text(cell: str) -> str:
    plain = " ".join(_MARKS.sub(" ", cell.replace("\\|", "|")).split())
    for first, last in (('"', '"'), ("“", "”"), ("„", "”")):
        if len(plain) > 1 and plain.startswith(first) and plain.endswith(last):
            return plain[1:-1]
    return "" if plain in ("-", "\u2013", "\u2014") else plain


def _times(cell: str, line: int) -> tuple[float, float]:
    found = _RANGE.match(cell.strip("* "))
    if found:
        start_min, start_s, end_min, end_s = found.groups()
        start = int(start_min or 0) * 60 + float(start_s.replace(",", "."))
        end = int(end_min or 0) * 60 + float(end_s.replace(",", "."))
        if start < end:
            return start, end
    raise SpecError([f"{BRIEF}, line {line}: write the time of a scene as 0:00-0:03, not '{cell}'"])


def storyboard(brief: str) -> tuple[Part, ...]:
    """Read the first table that has a column ``Time`` and a column with the script or the on-screen text."""
    columns: tuple[int, int] | None = None
    found: list[Part] = []
    for number, line in enumerate(brief.splitlines(), start=1):
        if not line.strip().startswith("|"):
            if found:
                break
            columns = None
            continue
        cells = _cells(line)
        if columns is None:
            names = [cell.strip("* ").lower() for cell in cells]
            text = next((names.index(name) for name in _TEXT_COLUMNS if name in names), None)
            if "time" in names and text is not None:
                columns = names.index("time"), text
        elif not all(re.fullmatch(":?-+:?", cell) for cell in cells):
            time, said = (cells[column] if column < len(cells) else "" for column in columns)
            found.append(Part(*_times(time, number), _text(said)))
    return tuple(found)


def _grouped(items: Iterable[captions.Caption]) -> tuple[Part, ...]:
    groups: list[Part] = []
    for item in sorted((item for item in items if item.kind == captions.SPEECH), key=lambda item: item.start):
        if groups and groups[-1].end - groups[-1].start < CAPTION_GROUP_S:
            last = groups[-1]
            groups[-1] = Part(last.start, max(last.end, item.end), f"{last.text} {item.text}")
        else:
            groups.append(Part(item.start, item.end, item.text))
    return tuple(groups)


def _scenes(spec: film.FilmSpec) -> tuple[Part, ...]:
    scenes = sorted(spec.scenes, key=lambda scene: scene.start)
    return tuple(
        Part(scene.start, scene.end, " ".join(" ".join(block.text.split()) for block in scene.blocks))
        for scene in scenes
    )


def _planned(project: Path) -> tuple[Part, ...]:
    brief = project / BRIEF
    return storyboard(brief.read_text(encoding="utf-8-sig", errors="replace")) if brief.is_file() else ()


def _difference(planned: tuple[Part, ...], duration: float) -> str:
    total = max((part.end for part in planned), default=duration)
    if abs(total - duration) <= STORYBOARD_TOLERANCE_S:
        return ""
    return f"the storyboard in {BRIEF} lasts {total:g} s and film.json {duration:g} s, the page follows film.json"


def read_script(project: Path, given: params.Given = params.NOTHING) -> Script:
    """Take the scenes of a text film, else the storyboard in ``brief.md``, else the captions."""
    path = engine_file(project)
    if path and path.name == "film.json":
        spec = film.load_spec(path, given=given)
        if any(scenes := _scenes(spec)) and any(part.text for part in scenes):
            note = _difference(_planned(project), spec.duration_s)
            return Script("scene", path.name, spec.duration_s, scenes, note)
    if planned := _planned(project):
        return Script("scene", BRIEF, max(part.end for part in planned), planned)
    texts = project / "data" / captions.FILE_NAME
    if texts.is_file() and (parts := _grouped(map(captions.unmarked, captions.load(texts)))):
        return Script("caption", texts.name, max(part.end for part in parts), parts)
    raise FileNotFoundError(
        f"there is no script in {project}: write scenes in data/film.json, a storyboard table with the columns Time "
        f"and On-screen text in {BRIEF}, or captions in data/{captions.FILE_NAME}"
    )
