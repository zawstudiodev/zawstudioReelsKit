"""The texts of a project that somebody reads: scenes, captions, the post and the page of an animated film."""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from reelskit.film import spec as film
from reelskit.motion.page_texts import PageText
from reelskit.motion.timeline import load_sequence
from reelskit.project import captions
from reelskit.schema import SpecError

POST_TEXTS = ("publish.md", "publish.*.md")
_PARAGRAPH = re.compile(r"\S.*?(?=\n[ \t]*\n|\s*\Z)", re.DOTALL)


@dataclass(frozen=True, slots=True)
class Part:
    """Text at one place of a file, such as a scene, a caption or a line."""

    place: str
    text: str
    start_s: float | None = None


@dataclass(frozen=True, slots=True)
class Passage:
    """Text in one language that is read in one go, so a quotation can start in one part and end in another one."""

    file: Path
    parts: tuple[Part, ...]


def _scenes(file: Path, spec: film.FilmSpec) -> Iterator[Passage]:
    for name, block in spec.blocks.items():
        if block.text.strip():
            yield Passage(file, (Part(name, block.text, block.start),))


def _captions(file: Path) -> Iterator[Passage]:
    """Read all captions as one text, because a sentence often goes on in the next one."""
    items = captions.load(file)
    yield Passage(
        file,
        tuple(
            Part(f"caption {number} at {captions.clock(item.start)}", item.text, item.start)
            for number, item in enumerate(items, start=1)
        ),
    )


def _post(file: Path) -> Iterator[Passage]:
    """Read the text of a post by paragraphs, because it can hold one in each language."""
    try:
        text = file.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise SpecError([f"{file.name}: is not saved as UTF-8, save it with the UTF-8 encoding"]) from None
    for paragraph in _PARAGRAPH.finditer(text):
        first = text.count("\n", 0, paragraph.start()) + 1
        lines = enumerate(paragraph[0].split("\n"), start=first)
        yield Passage(file, tuple(Part(f"line {number}", line) for number, line in lines))


def project_texts(project: Path, engine: Path | None) -> list[Passage]:
    """Read the texts that stand in the files of the project."""
    spec = film.load_spec(engine) if engine and engine.name == "film.json" else None
    spoken = Path(spec.captions.file) if spec and spec.captions else project / "data" / captions.FILE_NAME
    found = [*_scenes(engine, spec)] if engine and spec else []
    if spoken.is_file():
        found += _captions(spoken)
    for file in sorted({file for pattern in POST_TEXTS for file in project.glob(pattern)}):
        found += _post(file)
    return found


def page_passages(project: Path, page: Path, texts: list[PageText]) -> list[Passage]:
    """Name the part of ``data/timeline.json`` that plays when a text is on the screen, if the film has this file."""
    scenes = {}
    with suppress(OSError, ValueError):
        scenes = load_sequence(project / "data" / "timeline.json").parts
    found = []
    for item in texts:
        names = [name for name, part in scenes.items() if part.start <= item.start_s < part.end]
        place = f"scene {names[-1]}, " if names else ""
        found.append(Passage(page, (Part(f"{place}{captions.clock(item.start_s)}", item.text, item.start_s),)))
    return found
