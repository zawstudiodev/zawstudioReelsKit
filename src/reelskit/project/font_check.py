"""Finds the characters of the texts of a film that its fonts cannot draw."""

from __future__ import annotations

import json
from collections.abc import Iterator, Sequence
from pathlib import Path

from reelskit.delivery import settings
from reelskit.film.font import FontError, describe, load_font
from reelskit.motion.lint import without_comments
from reelskit.motion.page import font_files
from reelskit.project import theme

NOT_DRAWN = frozenset({"reel.json", "motion.json"})
PAGE_FILES = frozenset({".html", ".htm", ".js", ".mjs"})


def film_fonts(project: Path, engine: Path, root: Path) -> list[str]:
    """Return the font files that the film draws with, or nothing when the files do not say."""
    spec = settings.read_json(engine)
    style = spec.get("captions")
    own = style.get("font") if isinstance(style, dict) else None
    named = {"page": spec.get("page", ""), "font": own or spec.get("font", "")}
    page, font = map(str, theme.apply(named, root).values())
    if not page:
        return [font] if font and (root / font).is_file() else []
    files = font_files(page, root)
    return files + theme.font_files(root) if files else []


def _strings(value: object) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def texts(project: Path) -> Iterator[tuple[Path, str]]:
    """Yield every file of the project with the text that it can put on the screen."""
    for path in sorted((project / "data").glob("*.json")):
        if path.name not in NOT_DRAWN:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except ValueError:
                raise ValueError(f"{path.name} is not a JSON file in UTF-8") from None
            yield path, "\n".join(_strings(data))
    for path in sorted((project / "film").rglob("*")):
        suffix = path.suffix.lower()
        if suffix in PAGE_FILES and path.is_file():
            yield path, without_comments(path.read_text(encoding="utf-8", errors="replace"), suffix)


def problems(project: Path, root: Path, files: Sequence[str]) -> list[str]:
    """List the characters that none of the fonts has, for each text file that needs them."""
    fonts = []
    for file in files:
        try:
            fonts.append(load_font(root / file))
        except FontError as error:
            raise ValueError(f"{file} {error}") from None
    found = []
    for path, text in texts(project):
        first, *others = (font.missing(text) for font in fonts)
        missing = [char for char in first if all(char in other for other in others)]
        if missing:
            found.append(describe(" and ".join(files), missing, f" for {path.relative_to(project).as_posix()}"))
    return found
