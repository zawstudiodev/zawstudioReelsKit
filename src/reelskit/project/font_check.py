"""Looks for characters that the fonts of a film do not have."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from functools import partial
from pathlib import Path

from reelskit.film.font import Font, accent_notes, readable_font
from reelskit.film.spec import FilmSpec
from reelskit.film.validation import font_notes, missing_characters
from reelskit.motion import page_fonts
from reelskit.motion.render import survey
from reelskit.motion.spec import MotionSpec
from reelskit.project import captions


def _accents(texts: Iterable[tuple[str, str]], fonts: Mapping[str, Font | None]) -> list[str]:
    """Join the texts of each font, so that one note names all its letters."""
    joined: dict[str, str] = {}
    for name, text in texts:
        joined[name] = f"{joined.get(name, '')} {text}"
    return [note for name, text in joined.items() if (font := fonts[name]) for note in accent_notes(name, [font], text)]


def check_text_film(spec: FilmSpec, root: Path) -> page_fonts.Findings:
    """Compare the texts and the captions of a text film with the files of its fonts."""
    if spec.composition is not None:
        return page_fonts.Findings([], ["the fonts of a composition are in its HTML file, so they were not checked"])
    fonts = {name: readable_font(root / name) for name in spec.fonts}
    missing = [
        f"missing font file: {name} (put it in work/assets/fonts)" for name in fonts if not (root / name).is_file()
    ]
    problems = missing + missing_characters(spec, root)
    texts = [(block.font or spec.font, block.text) for block in spec.blocks.values()]
    if spec.captions is not None:
        items, name = captions.load(root / spec.captions.file), spec.captions.font or spec.font
        texts += [(name, item.text) for item in items]
        if fonts[name] is not None:
            problems += [f"captions: {problem}" for problem in captions.font_problems(items, root, [name])]
    return page_fonts.Findings(problems, font_notes(spec, root) + _accents(texts, fonts))


def check_animated_film(spec: MotionSpec, root: Path) -> page_fonts.Findings:
    """Open the page in a browser, because its code writes the texts."""
    return page_fonts.check(survey(spec, root, partial(page_fonts.look, spec)), root)
