"""Measures the contrast of text against the real picture behind it."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from reelskit.delivery.runner import run_ffmpeg
from reelskit.standards import CONTRAST_WORST_SHARE, LARGE_TEXT_PX, MIN_LARGE_TEXT_CONTRAST, MIN_TEXT_CONTRAST

CELL = 4

type Color = tuple[int, int, int]


class Ink(NamedTuple):
    """One line of text. ``box`` is left, top, width and height in layout pixels. ``outline`` is a ring of letters."""

    name: str
    box: tuple[float, float, float, float]
    color: Color
    size: float
    alpha: float = 1.0
    outline: Color | None = None
    outline_alpha: float = 1.0


@dataclass(frozen=True, slots=True)
class Finding:
    """The worst moment of one text."""

    name: str
    second: float
    contrast: float
    needed: float
    apca: float
    color: Color
    behind: Color

    @property
    def readable(self) -> bool:
        return self.contrast >= self.needed


def parse_color(value: str) -> tuple[Color, float]:
    """Read ``#RRGGBB`` or ``#RRGGBBAA`` as a color and its opacity."""
    channels = bytes.fromhex(value.removeprefix("#"))
    return (channels[0], channels[1], channels[2]), channels[3] / 255 if len(channels) > 3 else 1.0


def as_hex(color: Color) -> str:
    return "#" + "".join(f"{channel:02X}" for channel in color)


def blend(color: Color, alpha: float, under: Color) -> Color:
    r, g, b = (round(top * alpha + below * (1 - alpha)) for top, below in zip(color, under, strict=True))
    return r, g, b


@lru_cache(maxsize=65536)
def luminance(color: Color) -> float:
    """Return the relative luminance of WCAG 2.2."""
    r, g, b = (
        value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in (c / 255 for c in color)
    )
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def wcag(first: Color, second: Color) -> float:
    low, high = sorted((luminance(first), luminance(second)))
    return (high + 0.05) / (low + 0.05)


def apca(text: Color, background: Color) -> float:
    """Return the lightness contrast Lc of APCA 0.0.98G, positive for dark text on a light background."""

    def screen(color: Color) -> float:
        r, g, b = ((channel / 255) ** 2.4 for channel in color)
        y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
        return float(y + (0.022 - y) ** 1.414) if y < 0.022 else y

    ink, paper = screen(text), screen(background)
    if abs(paper - ink) < 0.0005:
        return 0.0
    if paper > ink:
        found = (paper**0.56 - ink**0.57) * 1.14
        return 0.0 if found < 0.1 else round((found - 0.027) * 100, 1)
    found = (paper**0.65 - ink**0.62) * 1.14
    return 0.0 if found > -0.1 else round((found + 0.027) * 100, 1)


class Picture(NamedTuple):
    """A frame in cells of ``CELL`` pixels, as rows of RGB bytes."""

    width: int
    height: int
    data: bytes

    def cells(self, box: tuple[float, float, float, float]) -> list[Color]:
        left, top, width, height = box
        columns = range(max(0, int(left // CELL)), min(self.width, int(-(-(left + width) // CELL))))
        rows = range(max(0, int(top // CELL)), min(self.height, int(-(-(top + height) // CELL))))
        found = []
        for row in rows:
            for column in columns:
                at = (row * self.width + column) * 3
                found.append((self.data[at], self.data[at + 1], self.data[at + 2]))
        return found


def read_picture(path: Path, width: int, height: int) -> Picture:
    """Read a frame of a film of ``width`` x ``height`` layout pixels in small cells."""
    size = width // CELL, height // CELL
    scale = f"scale={size[0]}:{size[1]}:flags=area,format=rgb24"
    data = run_ffmpeg("-i", path.resolve(), "-vf", scale, "-frames:v", "1", "-f", "rawvideo", "-")
    return Picture(*size, data)


def _on_cell(ink: Ink, cell: Color) -> tuple[float, Color, Color]:
    """Return the contrast, the letter color and the color next to the letters. An outline counts when it helps."""
    letters = blend(ink.color, ink.alpha, cell)
    found = wcag(letters, cell), letters, cell
    if ink.outline is None:
        return found
    ring = blend(ink.outline, ink.outline_alpha, cell)
    letters = blend(ink.color, ink.alpha, ring)
    return max(found, (wcag(letters, ring), letters, ring))


def measure(ink: Ink, picture: Picture, second: float) -> Finding | None:
    """Measure one line at one moment. A tenth of its area may be worse than the result."""
    found = sorted(_on_cell(ink, cell) for cell in picture.cells(ink.box))
    if not found:
        return None
    contrast, letters, behind = found[int(len(found) * CONTRAST_WORST_SHARE)]
    needed = MIN_LARGE_TEXT_CONTRAST if ink.size >= LARGE_TEXT_PX else MIN_TEXT_CONTRAST
    return Finding(ink.name, second, contrast, needed, apca(letters, behind), ink.color, behind)


def worst(findings: Iterable[Finding]) -> list[Finding]:
    """Keep the worst moment of each text, in the order in which the texts appear."""
    found: dict[str, Finding] = {}
    for finding in findings:
        kept = found.get(finding.name)
        if kept is None or finding.contrast / finding.needed < kept.contrast / kept.needed:
            found[finding.name] = finding
    return list(found.values())


def better_color(finding: Finding) -> str:
    """Return black or white, whichever the letters read better on, as the color of a plate."""
    plate = max(((0, 0, 0), (255, 255, 255)), key=lambda shade: wcag(finding.color, shade))
    return as_hex(plate)


def moments(start: float, end: float, step: float) -> Sequence[float]:
    """Return the seconds from ``start`` every ``step``, and the last one before ``end``."""
    if end < start:
        return []
    found = [start + index * step for index in range(int((end - start) / step) + 1)]
    return found if end - found[-1] < 1e-9 else [*found, end]
