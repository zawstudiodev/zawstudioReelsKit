"""Finds texts of a text film that are hard to read on the color behind them.

The colors come from ``film.json``, so this needs no render. Text on a video clip has no known background.
"""

from __future__ import annotations

from pathlib import Path

from reelskit.film.font import readable_font
from reelskit.film.layout import Area, TextBlock, line_widths
from reelskit.film.spec import FilmSpec, Scene
from reelskit.standards import LARGE_TEXT_SIZE, MIN_CONTRAST, MIN_LARGE_CONTRAST


def _levels(color: str) -> list[float]:
    return [int(color[index : index + 2], 16) / 255 for index in (1, 3, 5)]


def _luminance(levels: list[float]) -> float:
    red, green, blue = (level / 12.92 if level <= 0.04045 else ((level + 0.055) / 1.055) ** 2.4 for level in levels)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(first: list[float], second: list[float]) -> float:
    """Return the contrast of two colors from 1 to 21, as WCAG 2.2 defines it."""
    dark, light = sorted((_luminance(first), _luminance(second)))
    return (light + 0.05) / (dark + 0.05)


def _over(below: list[float], effect: str, opacity: float) -> list[float]:
    return [old + (new - old) * opacity for old, new in zip(below, _levels(effect), strict=True)]


def text_contrast(block: TextBlock, surface: str) -> float:
    """Return the contrast of the letters to what touches them. A shadow does not count, it is only on two sides."""
    around = _levels(surface)
    for effect in (block.plate, block.outline):
        if effect:
            around = _over(around, effect.color, effect.opacity)
    return contrast(_levels(block.color), around)


def _surface(spec: FilmSpec, scene: Scene, block: Scene, areas: list[Area]) -> str | None:
    """Return the one color behind a whole text, or None when it is not known or there are several."""
    shown = [other for other in spec.scenes if max(other.start, block.start) < min(other.end, block.end)]
    if any(other.clip for other in shown):
        return None
    color = spec.background
    for owner, box in ((other, box) for other in shown for box in other.boxes):
        place = Area(box.x, box.y, box.w, box.h)
        if owner is scene and all(place.contains(area) for area in areas):
            color = box.color
        elif any(place.meets(area) for area in areas):
            return None
    return color


def contrast_notes(spec: FilmSpec, root: Path) -> list[str]:
    """Name each text whose contrast is too low, with a way to repair it."""
    fonts = {name: readable_font(root / name) for name in spec.fonts}
    notes: list[str] = []
    owners = [scene for scene in spec.scenes for _ in scene.blocks]
    for (name, block), scene in zip(spec.blocks.items(), owners, strict=True):
        areas = block.areas(line_widths(block, fonts[block.font or spec.font]))
        surface = _surface(spec, scene, block, areas)
        needed = MIN_LARGE_CONTRAST if block.size >= LARGE_TEXT_SIZE else MIN_CONTRAST
        if surface and (found := text_contrast(block, surface)) < needed:
            advice = (
                "change the color or opacity of its plate" if block.plate else 'add "plate": {} or change its color'
            )
            notes.append(f"{name}: the text has a contrast of {found:.1f}:1 and needs {needed:g}:1, {advice}")
    return notes
