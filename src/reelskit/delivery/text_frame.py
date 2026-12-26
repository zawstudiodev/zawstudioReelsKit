"""Pictures of a film together with the texts that they show, the same for every engine."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from reelskit.delivery.runner import run_ffmpeg
from reelskit.standards import (
    LARGE_BOLD_SCREEN_TEXT,
    LARGE_SCREEN_TEXT,
    MIN_CONTRAST,
    MIN_LARGE_CONTRAST,
    MIN_SCREEN_TEXT,
    PHONE_WIDTH,
)

DARK, LIGHT = "#000000", "#FFFFFF"
QUOTE_LENGTH = 40
_DECODE = (
    "[1]{0}[dark];[2]{0}[light];[dark][light]blend=all_mode=difference[letters];"
    "[0]{0}[picture];[picture][letters]vstack"
)


@dataclass(frozen=True, slots=True)
class ShownText:
    """Text on a picture, in layout pixels. ``size`` is its font size as painted, ``name`` its place in the film."""

    text: str
    left: float
    top: float
    right: float
    bottom: float
    size: float
    bold: bool = False
    name: str = ""

    @property
    def quote(self) -> str:
        words = " ".join(self.text.split())
        return f'"{words}"' if len(words) <= QUOTE_LENGTH else f'"{words[:QUOTE_LENGTH].rstrip()}..."'


@dataclass(frozen=True, slots=True)
class TextFrame:
    """One moment of a film as a PNG file, and the same moment with black and with white letters.

    Letters can have any color, gradient or shadow. The two other pictures differ only in the pixels of the letters.
    ``output`` is the same moment at another size, when a picture of the output size was wanted.
    """

    picture: Path
    dark: Path
    light: Path
    width: int
    height: int
    texts: tuple[ShownText, ...] = ()
    output: Path | None = None

    def pixels(self) -> Pixels:
        """Read the picture and its letters in the size of the layout."""
        inputs = [part for file in (self.picture, self.dark, self.light) for part in ("-i", file)]
        graph = _DECODE.format(f"scale={self.width}:{self.height}:flags=bilinear,format=gbrp")
        raw = ("-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-")
        return Pixels(self.width, self.height, run_ffmpeg(*inputs, "-filter_complex", graph, *raw))


@dataclass(frozen=True, slots=True)
class Pixels:
    """RGB picture with a second one below it, which is black beside a letter and white where one fills the pixel.

    A browser can place the edge of a letter between the red, green and blue part of one pixel, so each has its own
    value there.
    """

    width: int
    height: int
    data: bytes

    def row(self, y: int, left: int, right: int) -> bytes:
        start = y * self.width
        return self.data[(start + left) * 3 : (start + right) * 3]

    def letters(self, y: int, left: int, right: int) -> bytes:
        return self.row(self.height + y, left, right)


def screen_size(size: float, picture_width: int, screen_width: float = PHONE_WIDTH) -> float:
    """Return how high a text is on the screen of a phone, where the picture is ``screen_width`` points wide."""
    return size * screen_width / picture_width


def smallest_size(picture_width: int, screen_width: float = PHONE_WIDTH) -> float:
    """Return the font size in the layout that is still readable on the screen of a phone."""
    return MIN_SCREEN_TEXT * picture_width / screen_width


def needed_contrast(text: ShownText, picture_width: int, screen_width: float = PHONE_WIDTH) -> float:
    """Return the contrast that WCAG asks for. Large text needs less."""
    limit = LARGE_BOLD_SCREEN_TEXT if text.bold else LARGE_SCREEN_TEXT
    is_large = screen_size(text.size, picture_width, screen_width) >= limit
    return MIN_LARGE_CONTRAST if is_large else MIN_CONTRAST
