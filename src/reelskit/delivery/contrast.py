"""Measures the contrast between the letters of a text and the picture right next to them, as a viewer sees both.

The engines draw every moment three times: as it is, with white and with black letters. Only the letters differ
between the last two, so they show which pixels are letters, also over a video and with transparent text. Everything
else is the background, with its plates, shadows and outlines.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import pairwise
from operator import attrgetter

from reelskit.standards import (
    CONTRAST_STEP_S,
    LARGE_BOLD_TEXT_SIZE,
    LARGE_TEXT_SIZE,
    MIN_CONTRAST,
    MIN_LARGE_CONTRAST,
)

BOLD_WEIGHT = 700
MAX_QUOTE = 40
WHITE = "#FFFFFF"
BLACK = "#000000"
EDGE_WIDTH = 3
SOLID_SHARE = 0.9
UNTOUCHED = 2
WEAKEST_LETTERS = 26
MIN_SQUARE = 16
MIN_PIXELS = 8
ROWS_PER_LETTER = 32
MAX_GAP_S = CONTRAST_STEP_S * 1.5
LUMINANCE = (0.2126, 0.7152, 0.0722)
LINEAR = [
    value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in (n / 255 for n in range(256))
]

type Color = tuple[int, int, int]
type Box = tuple[float, float, float, float]


@dataclass(frozen=True, slots=True)
class Picture:
    """RGB pixels of one moment: the film as it is, and the same with white and with black letters."""

    width: int
    film: bytes
    white: bytes
    black: bytes

    def changes(self, y: int, left: int, right: int) -> list[int]:
        """Return how much of each pixel in a part of a row belongs to a letter, from 0 to 255, by its green value."""
        row = slice((y * self.width + left) * 3 + 1, (y * self.width + right) * 3, 3)
        return [abs(white - black) for white, black in zip(self.white[row], self.black[row], strict=True)]

    def differences(self, place: int) -> list[int]:
        """Return the same for the red, green and blue value of one pixel. Browsers smooth small letters by color."""
        pixel = slice(place, place + 3)
        return [abs(white - black) for white, black in zip(self.white[pixel], self.black[pixel], strict=True)]

    def mean_color(self, places: Sequence[int]) -> Color:
        red, green, blue = (round(sum(self.film[place + n] for place in places) / len(places)) for n in range(3))
        return red, green, blue


@dataclass(frozen=True, slots=True)
class Reading:
    """Contrast of one text at one moment, in the square of its box where it is the lowest.

    ``strength`` is the visible share of the letters. It is below 1 during a fade and for a transparent text.
    ``darkest`` and ``lightest`` are the luminance of the backgrounds in the whole box.
    """

    time: float
    contrast: float
    letters: Color
    background: Color
    strength: float
    darkest: float
    lightest: float


@dataclass(frozen=True, slots=True)
class Text:
    """Text of a film with all its readings. ``plate`` says how the project can put a plate behind it."""

    scene: str
    text: str
    needed: float
    plate: str
    readings: tuple[Reading, ...]

    def __str__(self) -> str:
        return title(self.scene, self.text)

    @property
    def worst(self) -> Reading:
        return lowest(self.readings)

    @property
    def passes(self) -> bool:
        return self.worst.contrast >= self.needed

    @property
    def tone(self) -> str:
        """Return the tone of the plate that this text would need."""
        light = luminance(self.worst.letters)
        return "dark" if ratio(light, 0) >= ratio(light, 1) else "light"

    def better_color(self) -> tuple[str, float] | None:
        """Return white or black with its contrast when one of them is enough at every moment without a fade."""
        shown = steady(self.readings)
        contrasts = {
            WHITE: ratio(1, max(reading.lightest for reading in shown)),
            BLACK: ratio(0, min(reading.darkest for reading in shown)),
        }
        color, contrast = max(contrasts.items(), key=lambda item: item[1])
        return (color, contrast) if contrast >= self.needed else None


def title(scene: str, text: str) -> str:
    """Name a text in messages by its scene and its first words."""
    return f'{scene} "{text if len(text) <= MAX_QUOTE else text[:MAX_QUOTE].rstrip() + "..."}"'


def luminance(color: Color) -> float:
    """Return the relative luminance of WCAG 2.2, from 0 for black to 1 for white."""
    return sum(weight * LINEAR[value] for weight, value in zip(LUMINANCE, color, strict=True))


def ratio(first: float, second: float) -> float:
    """Return the contrast of two luminances, from 1 to 21."""
    return (max(first, second) + 0.05) / (min(first, second) + 0.05)


def needed_contrast(size: float, *, bold: bool) -> float:
    return MIN_LARGE_CONTRAST if size >= (LARGE_BOLD_TEXT_SIZE if bold else LARGE_TEXT_SIZE) else MIN_CONTRAST


def steady(readings: Sequence[Reading]) -> list[Reading]:
    """Leave out the moments of a fade, when a text is weaker than at its best."""
    limit = SOLID_SHARE * max(reading.strength for reading in readings)
    return [reading for reading in readings if reading.strength >= limit]


def lowest(readings: Sequence[Reading]) -> Reading:
    """Return the lowest contrast that a text keeps for two readings in a row, so a short flash behind it is no fault.

    A text that is never read twice in a row gives its lowest reading.
    """
    contrast = attrgetter("contrast")
    shown = steady(readings)
    pairs = [pair for pair in pairwise(shown) if pair[1].time - pair[0].time <= MAX_GAP_S]
    return min([max(pair, key=contrast) for pair in pairs] or shown, key=contrast)


def _rows(picture: Picture, box: Box, step: int) -> Iterator[tuple[int, int, list[int]]]:
    """Yield the row number, the first column and the changes of some rows of a box, a bit wider than the box."""
    left, top, right, bottom = map(round, box)
    left, right = max(0, left - EDGE_WIDTH), min(picture.width, right + EDGE_WIDTH)
    height = len(picture.film) // (picture.width * 3)
    if left < right:
        for y in range(max(0, top), min(height, bottom), step):
            yield y, left, picture.changes(y, left, right)


def measure(picture: Picture, box: Box, size: float, time: float) -> Reading | None:
    """Read the contrast of a text in squares as large as its letters, because a photo is not equally light everywhere.

    Letters are the pixels that change fully. The background is what does not change close to an edge of a letter.
    Nothing is returned for a text that is covered or too small.
    """
    rows = list(_rows(picture, box, max(1, round(size / ROWS_PER_LETTER))))
    strongest = max((max(changes) for _, _, changes in rows), default=0)
    if strongest < WEAKEST_LETTERS:
        return None
    square, solid, half = max(MIN_SQUARE, round(size)), strongest * SOLID_SHARE, strongest / 2
    letters: dict[tuple[int, int], list[int]] = defaultdict(list)
    around: dict[tuple[int, int], list[int]] = defaultdict(list)
    for y, left, changes in rows:
        beside = zip(changes, changes[EDGE_WIDTH:], changes[2 * EDGE_WIDTH :], strict=False)
        for x, (before, change, after) in enumerate(beside, start=left + EDGE_WIDTH):
            place = (y * picture.width + x) * 3
            if change >= solid:
                if min(picture.differences(place)) >= solid:
                    letters[y // square, x // square].append(place)
            elif change <= UNTOUCHED and max(before, after) >= half and max(picture.differences(place)) <= UNTOUCHED:
                around[y // square, x // square].append(place)
    return _weakest_square(picture, letters, around, time, strongest / 255)


def _weakest_square(
    picture: Picture,
    letters: dict[tuple[int, int], list[int]],
    around: dict[tuple[int, int], list[int]],
    time: float,
    strength: float,
) -> Reading | None:
    pairs = [
        (picture.mean_color(places), picture.mean_color(around[square]))
        for square, places in letters.items()
        if min(len(places), len(around.get(square, ()))) >= MIN_PIXELS
    ]
    if not pairs:
        return None
    contrast, text, background = min((ratio(luminance(a), luminance(b)), a, b) for a, b in pairs)
    backgrounds = [luminance(color) for _, color in pairs]
    return Reading(time, contrast, text, background, strength, min(backgrounds), max(backgrounds))
