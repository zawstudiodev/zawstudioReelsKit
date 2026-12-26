"""Checks a cover for the places where people see it: the whole picture and a small tile of a profile grid."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from math import ceil
from operator import itemgetter

from reelskit.delivery.contrast import Contrast, hex_color, measure
from reelskit.delivery.sharpness import edge_width
from reelskit.delivery.stills import grid_part
from reelskit.delivery.text_frame import ShownText, TextFrame, needed_contrast, smallest_size
from reelskit.standards import GRID_COLUMNS, MAX_COVER_BLUR, OUTSIDE_TOLERANCE, PHONE_WIDTH

TILE_WIDTH = PHONE_WIDTH // GRID_COLUMNS
SIDES = ("left", "top", "right", "bottom")
MAX_MESSAGES = 3


@dataclass(frozen=True, slots=True)
class Cover:
    """One cover with what was measured on it. ``at_s`` is None for the cover that the film file describes."""

    at_s: float | None
    frame: TextFrame
    contrasts: tuple[Contrast | None, ...]
    edge_width: float | None

    @property
    def name(self) -> str:
        return "own cover" if self.at_s is None else f"{self.at_s:g} s"

    @property
    def largest(self) -> ShownText | None:
        return max(self.frame.texts, key=lambda text: text.size, default=None)

    @property
    def lowest(self) -> Contrast | None:
        return min(filter(None, self.contrasts), key=lambda contrast: contrast.ratio, default=None)

    def is_readable(self, text: ShownText) -> bool:
        """Tell whether the letters of a text are large enough for the tile of a profile grid."""
        return text.size >= smallest_size(self.frame.width, TILE_WIDTH)


def examine(at_s: float | None, frame: TextFrame) -> Cover:
    pixels = frame.pixels() if frame.texts else None
    contrasts = tuple(measure(pixels, text) if pixels else None for text in frame.texts)
    return Cover(at_s, frame, contrasts, edge_width(frame.picture))


def _beyond(text: ShownText, part: tuple[float, float, float, float]) -> tuple[float, str]:
    """Return how far a text leaves a part of the picture, and at which side."""
    left, top, right, bottom = part
    distances = left - text.left, top - text.top, text.right - right, text.bottom - bottom
    return max(zip(distances, SIDES, strict=True), key=itemgetter(0))


def _cut_texts(cover: Cover) -> Iterator[str]:
    part = grid_part(cover.frame.width, cover.frame.height)
    for text in cover.frame.texts:
        distance, side = _beyond(text, part)
        if distance > OUTSIDE_TOLERANCE:
            axis = SIDES.index(side) % 2
            limits = f"{'xy'[axis]} {part[axis]:.0f} to {part[axis + 2]:.0f} px"
            where = f"by {distance:.0f} px at the {side}, the grid shows only {limits}"
            yield f"a 3:4 profile grid cuts the text {text.quote} {where}"


def _small_texts(cover: Cover) -> Iterator[str]:
    """A small line under a readable title is fine, so only a cover without any readable text is reported."""
    largest = cover.largest
    if largest is not None and not cover.is_readable(largest):
        needed = ceil(smallest_size(cover.frame.width, TILE_WIDTH))
        size = f"its largest text {largest.quote} is {largest.size:.0f} px, a small tile needs {needed} px"
        yield f"no text can be read in a profile grid, {size}"


def _faint_texts(cover: Cover) -> Iterator[str]:
    for text, contrast in zip(cover.frame.texts, cover.contrasts, strict=True):
        screen = TILE_WIDTH if cover.is_readable(text) else PHONE_WIDTH
        needed = needed_contrast(text, cover.frame.width, screen)
        if contrast is not None and contrast.ratio < needed:
            colors = f"{hex_color(contrast.letters)} on {hex_color(contrast.beside)}"
            yield f"the text {text.quote} has a contrast of {contrast}, {colors}, it needs {needed:g}:1"


def _soft_edges(cover: Cover) -> Iterator[str]:
    if cover.edge_width is not None and cover.edge_width > MAX_COVER_BLUR:
        width = f"its edges are {cover.edge_width:.0f} px wide, a sharp picture stays below {MAX_COVER_BLUR} px"
        yield f"the picture may be blurred, {width}"


def _shorten(messages: Iterable[str]) -> list[str]:
    found = list(messages)
    more = len(found) - MAX_MESSAGES
    return found if more <= 0 else [*found[:MAX_MESSAGES], f"the same problem in more texts: {more}"]


def problems(cover: Cover) -> list[str]:
    kinds = _cut_texts(cover), _small_texts(cover), _faint_texts(cover), _soft_edges(cover)
    return [message for kind in kinds for message in _shorten(kind)]
