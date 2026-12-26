"""Finds the texts of an animated film that its fonts cannot write. ``page_texts.js`` reads the texts from the page."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from itertools import chain
from pathlib import Path
from typing import Any, NamedTuple
from urllib.parse import unquote, urlsplit

from reelskit.film.font import Font, FontError, accent_notes, describe, load_font
from reelskit.motion.camera import Camera
from reelskit.motion.spec import MotionSpec
from reelskit.standards import OUTSIDE_LIMIT_S

HOST = "127.0.0.1"
MAX_QUOTE = 40
NOT_CHECKED = ", so its characters were not checked"
SCRIPT = Path(__file__).with_name("page_texts.js")


class PageText(NamedTuple):
    """A text of the page. ``families`` are its fonts in the order in which the browser tries them."""

    text: str
    families: tuple[str, ...]


class PageFonts(NamedTuple):
    """The files of every font family, by its name in small letters, and the line of the page that has the text."""

    faces: dict[str, tuple[str, ...]]
    texts: dict[PageText, str]


class Findings(NamedTuple):
    problems: list[str]
    notes: list[str]


def look(spec: MotionSpec, camera: Camera) -> PageFonts:
    """Go through the film in steps that are short enough for every text that people can read."""
    script = SCRIPT.read_text(encoding="utf-8")
    faces: dict[str, dict[str, None]] = {}
    texts: dict[PageText, str] = {}
    for step in range(math.ceil(spec.duration / OUTSIDE_LIMIT_S)):
        answer: dict[str, Any] = camera.ask(round(step * OUTSIDE_LIMIT_S, 3), script)
        for family, files in answer["faces"].items():
            faces.setdefault(family, {}).update(dict.fromkeys(files))
        for group in answer["written"]:
            for text, line in group["texts"].items():
                texts.setdefault(PageText(text, tuple(group["families"])), line)
    return PageFonts({family: tuple(files) for family, files in faces.items()}, texts)


def _name(address: str) -> str:
    return unquote(urlsplit(address).path).lstrip("/")


def _load(address: str, root: Path) -> Font:
    if urlsplit(address).scheme == "data":
        raise FontError("a font is written into the page")
    if urlsplit(address).hostname != HOST:
        raise FontError(f"{address} is on another server")
    try:
        return load_font(root / _name(address))
    except FontError as error:
        raise FontError(f"{_name(address)} {error}") from None


def _missing(text: str, fonts: Sequence[Font]) -> list[str]:
    """Return the characters that none of the fonts has, because the browser takes them from the next one."""
    first, *others = (font.missing(text) for font in fonts)
    return [char for char in first if all(char in other for other in others)]


def _first_lines(lines: Mapping[str, str], fonts: Sequence[Font]) -> dict[str, str]:
    """Return every missing character with the first line that has it."""
    found: dict[str, str] = {}
    for text, line in lines.items():
        for char in _missing(text, fonts):
            found.setdefault(char, line)
    return found


def _place(line: str) -> str:
    quote = line if len(line) <= MAX_QUOTE else f"{line[:MAX_QUOTE].rstrip()}..."
    return f", first in '{quote}'"


def _load_all(addresses: Iterable[str], root: Path) -> tuple[dict[str, Font], list[str]]:
    """Return the fonts that can be read, and a note for each of the others."""
    fonts: dict[str, Font] = {}
    notes: list[str] = []
    for address in dict.fromkeys(addresses):
        try:
            fonts[address] = _load(address, root)
        except FontError as error:
            notes.append(f"{error}{NOT_CHECKED}")
    return fonts, notes


def _files(page: PageFonts, families: Iterable[str]) -> tuple[str, ...]:
    return tuple(file for family in families for file in page.faces.get(family.lower(), ()))


def _by_files(page: PageFonts) -> dict[tuple[str, ...], dict[str, str]]:
    """Return the texts that use the same font files, each with the line of the page that has it."""
    groups: dict[tuple[str, ...], dict[str, str]] = {}
    for (text, families), line in page.texts.items():
        groups.setdefault(_files(page, families), {}).setdefault(text, line)
    return groups


def check(page: PageFonts, root: Path) -> Findings:
    """Compare every text with the files of its fonts. One message holds all that is missing in the same fonts."""
    loaded, notes = _load_all(chain.from_iterable(page.faces.values()), root)
    problems: list[str] = []
    for files, lines in _by_files(page).items():
        if not files or any(file not in loaded for file in files):
            continue
        fonts, name = [loaded[file] for file in files], " and ".join(map(_name, files))
        if missing := _first_lines(lines, fonts):
            problems.append(describe(name, list(missing), _place(next(iter(missing.values())))))
        notes += accent_notes(name, fonts, " ".join(lines))
    unnamed = {families: None for _, families in page.texts if not _files(page, families)}
    notes += [f"the film page names no font file for {', '.join(names)}{NOT_CHECKED}" for names in unnamed]
    return Findings(problems, notes)
