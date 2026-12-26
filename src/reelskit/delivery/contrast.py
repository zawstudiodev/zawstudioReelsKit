"""Measures the contrast between the letters of a text and what is right next to them on a finished picture.

A plate, a shadow, an outline or a photo under the text therefore counts as it looks. The formulas come from WCAG 2.2,
https://www.w3.org/TR/WCAG22/#dfn-contrast-ratio.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import batched
from math import ceil, floor
from operator import attrgetter

from reelskit.delivery.text_frame import Pixels, ShownText

type Color = tuple[int, int, int]

ROWS_PER_LETTER = 40
SAMPLES_PER_LETTER = 12
FAINTEST_LETTER = 26
CLEAN_PIXEL = 3
CLEAN, LETTER, EDGE = b".Le"
LINE_STEP = 1.2
_LINEAR = tuple(n / 3294.6 if n <= 10 else ((n / 255 + 0.055) / 1.055) ** 2.4 for n in range(256))
_LEFT_SIDE, _RIGHT_SIDE = re.compile(rb"\.e*(L{1,12})"), re.compile(rb"(L{1,12})e*\.")
_ratio = attrgetter("ratio")


@dataclass(frozen=True, slots=True)
class Contrast:
    """Contrast ratio from 1 to 21, with the color of the letters and the color beside them."""

    ratio: float
    letters: Color
    beside: Color

    def __str__(self) -> str:
        """Round down, because a text with 4.46 does not reach a limit of 4.5."""
        return f"{floor(self.ratio * 10) / 10:.1f}:1"


def luminance(color: Color) -> float:
    red, green, blue = (_LINEAR[value] for value in color)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast_ratio(first: Color, second: Color) -> float:
    darker, lighter = sorted((luminance(first), luminance(second)))
    return (lighter + 0.05) / (darker + 0.05)


def hex_color(color: Color) -> str:
    return "#" + bytes(color).hex().upper()


@dataclass(frozen=True, slots=True)
class _Row:
    """One line of pixels through a text. ``strongest`` is the highest cover of the whole text."""

    colors: bytes
    covers: bytes
    strongest: int

    def _kind(self, lowest: int, highest: int) -> int:
        if highest <= CLEAN_PIXEL:
            return CLEAN
        return LETTER if 2 * lowest >= self.strongest else EDGE

    def pairs(self) -> Iterator[tuple[int, int]]:
        """Return the places of a letter pixel and of the clean pixel beside it, for both sides of every stroke.

        The letter pixel is the fullest one of the stroke, because its color is the least mixed.
        """
        lowest = bytes(map(min, batched(self.covers, 3, strict=True)))
        highest = map(max, batched(self.covers, 3, strict=True))
        kinds = bytes(map(self._kind, lowest, highest, strict=True))
        for side in _LEFT_SIDE.finditer(kinds):
            yield max(range(*side.span(1)), key=lowest.__getitem__), side.start()
        for side in _RIGHT_SIDE.finditer(kinds):
            yield max(range(*side.span(1)), key=lowest.__getitem__), side.end() - 1

    def color(self, x: int) -> Color:
        red, green, blue = self.colors[3 * x : 3 * x + 3]
        return red, green, blue

    def letter_color(self, x: int, beside: Color) -> Color:
        """Take the background out of a pixel on the soft edge of a letter, which holds a part of both."""
        mixed = zip(self.color(x), beside, self.covers[3 * x : 3 * x + 3], strict=True)
        values = (round(below + (value - below) * self.strongest / cover) for value, below, cover in mixed)
        red, green, blue = (min(max(value, 0), 255) for value in values)
        return red, green, blue

    def samples(self) -> Iterator[tuple[int, Contrast]]:
        for letter, clean in self.pairs():
            beside = self.color(clean)
            color = self.letter_color(letter, beside)
            yield letter, Contrast(contrast_ratio(color, beside), color, beside)


def _rows(pixels: Pixels, text: ShownText) -> dict[int, _Row]:
    """Read lines through the text, close enough to meet every letter often."""
    edge = round(4 + text.size / 10)
    left, right = max(floor(text.left) - edge, 0), min(ceil(text.right) + edge, pixels.width)
    top, bottom = max(floor(text.top), 0), min(ceil(text.bottom), pixels.height)
    if left >= right:
        return {}
    lines = range(top, bottom, max(1, round(text.size / ROWS_PER_LETTER)))
    covers = {y: pixels.letters(y, left, right) for y in lines}
    strongest = max(map(max, covers.values()), default=0)
    if strongest < FAINTEST_LETTER:
        return {}
    return {y: _Row(pixels.row(y, left, right), row, strongest) for y, row in covers.items()}


def _median(found: list[Contrast]) -> Contrast:
    return sorted(found, key=_ratio)[len(found) // 2]


def measure(pixels: Pixels, text: ShownText) -> Contrast | None:
    """Return the contrast of the letter that is the hardest to read, or None for a text without visible letters.

    The text is cut into parts as large as one letter. The middle value of a part ignores single pixels of a photo.
    """
    parts: dict[tuple[int, int], list[Contrast]] = {}
    for y, row in _rows(pixels, text).items():
        for x, sample in row.samples():
            place = int(x / text.size), int((y - text.top) / (text.size * LINE_STEP))
            parts.setdefault(place, []).append(sample)
    full = [part for part in parts.values() if len(part) >= SAMPLES_PER_LETTER]
    every = [sample for part in parts.values() for sample in part]
    return min(map(_median, full or [every]), key=_ratio) if every else None
