"""A ring at every click and a large cursor, drawn on a screen recording before the camera moves over it."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import pairwise
from math import ceil, hypot
from typing import NamedTuple

from reelskit.film.moves import Ease, Step, Track, track
from reelskit.film.picture_stream import opened, png

SCREEN_LINES = 1080
RING_SIDE = 96
RING_STROKE = 7
RING_S = 0.5
ARROW = ((0, 0), (0, 17), (3.9, 13.4), (6.4, 19.4), (9.3, 18.2), (6.8, 12.3), (12, 12))
ARROW_EDGE = 1.6
ARROW_COLOR = b"\x14\x16\x1c"
EDGE_COLOR = b"\xff\xff\xff"


class Spot(NamedTuple):
    """Place in a picture as shares of its width and height."""

    x: float
    y: float


def _covered(distance: float) -> float:
    """Return how much of a pixel is inside of a shape whose edge is this far from the middle of the pixel."""
    return min(max(distance + 0.5, 0), 1)


def _ring(side: int, stroke: float, done: float, color: bytes) -> bytes:
    """Draw a ring that grows and fades until ``done`` is 1. One quarter is enough, the others are its mirror."""
    half, radius = side // 2, side / 2 * (0.35 + 0.55 * done)
    rows: list[bytes] = []
    for down in range(half):
        distances = (hypot(half - across - 0.5, half - down - 0.5) for across in range(half))
        shares = (_covered(stroke / 2 - abs(distance - radius)) * (1 - done) for distance in distances)
        pixels = [color + bytes([round(255 * share)]) for share in shares]
        rows.append(b"".join([*pixels, *reversed(pixels)]))
    return png((2 * half, 2 * half), [*rows, *reversed(rows)], has_colors=True)


def _edge_distance(x: float, y: float) -> float:
    """Return how far a point is from the outline of the arrow. It is negative outside."""
    nearest, is_inside = float("inf"), False
    for (x1, y1), (x2, y2) in pairwise([*ARROW, ARROW[0]]):
        along = min(max(((x - x1) * (x2 - x1) + (y - y1) * (y2 - y1)) / ((x2 - x1) ** 2 + (y2 - y1) ** 2), 0), 1)
        nearest = min(nearest, hypot(x - x1 - along * (x2 - x1), y - y1 - along * (y2 - y1)))
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            is_inside = not is_inside
    return nearest if is_inside else -nearest


def _arrow_pixel(x: float, y: float, unit: float) -> bytes:
    distance = _edge_distance(x, y) * unit
    dark = _covered(distance)
    color = bytes(
        round(dark * inner + (1 - dark) * outer) for inner, outer in zip(ARROW_COLOR, EDGE_COLOR, strict=True)
    )
    return color + bytes([round(255 * _covered(distance + ARROW_EDGE * unit))])


def _arrow(unit: float) -> bytes:
    """Draw a dark arrow with a light edge, so that it is visible on every window. Its tip is ``ARROW_EDGE`` inside."""
    width, height = (ceil((max(sides) + 2 * ARROW_EDGE) * unit) for sides in zip(*ARROW, strict=True))
    places = [[(side + 0.5) / unit - ARROW_EDGE for side in range(length)] for length in (width, height)]
    rows = (b"".join(_arrow_pixel(x, y, unit) for x in places[0]) for y in places[1])
    return png((width, height), rows, has_colors=True)


@dataclass(frozen=True, slots=True)
class Pointer:
    """Rings and cursor of one scene of ``count`` frames. ``size`` is the one of the recording.

    ``clicks`` holds the frame and the place of every click. ``way`` is the first place of the cursor and its moves.
    """

    size: tuple[int, int]
    count: int
    fps: int
    clicks: tuple[tuple[int, Spot], ...] = ()
    ring_color: str = ""
    way: tuple[Spot, tuple[Step[Spot], ...]] | None = None
    cursor_scale: float = 1

    @property
    def _unit(self) -> float:
        """Return the pixels of the recording for one pixel of a screen with 1080 lines."""
        return min(self.size) / SCREEN_LINES

    @property
    def _ring_side(self) -> int:
        return 2 * round(RING_SIDE * self._unit / 2)

    @property
    def _ring_frames(self) -> int:
        return max(round(RING_S * self.fps), 1)

    def _ring_steps(self) -> Iterator[tuple[int, int]]:
        """Return the frames with a new picture of a ring, and how old the ring is. The next click ends it."""
        for first, end in pairwise([*(frame for frame, _ in self.clicks), self.count]):
            for age in range(self._ring_frames + 1):
                if 0 <= first + age < min(end, self.count):
                    yield first + age, age

    def files(self, number: int) -> dict[str, bytes]:
        """Return the pictures by file name."""
        found: dict[str, bytes] = {}
        if ages := [age for _, age in self._ring_steps()]:
            stroke, color = RING_STROKE * self._unit, bytes.fromhex(self.ring_color[1:])
            rings = {age: _ring(self._ring_side, stroke, age / self._ring_frames, color) for age in set(ages)}
            found[f"ring{number}.png"] = b"".join(rings[age] for age in ages)
        if self.way:
            found[f"cursor{number}.png"] = _arrow(self._arrow_unit)
        return found

    @property
    def _arrow_unit(self) -> float:
        return self.cursor_scale * self._unit

    def _place(self, first: Spot, steps: Sequence[Step[Spot]], middle: float) -> str:
        """Return where the filter ``overlay`` puts the corner of a picture whose ``middle`` is at the spot."""
        spots = [first, *(step.state for step in steps)]
        across, down = (
            track([share * length - middle for share in shares], steps)
            for shares, length in zip(zip(*spots, strict=True), self.size, strict=True)
        )
        return f"x='{self._rounded(across)}':y='{self._rounded(down)}'"

    def _rounded(self, side: Track) -> str:
        return f"round({side.expression(f't*{self.fps}')})"

    def filters(self, number: int) -> list[str]:
        """Return the filters that draw on the pictures of the scene."""
        drawn: list[str] = []
        if frames := [frame for frame, _ in self._ring_steps()]:
            (_, first), *others = self.clicks
            jumps = [Step(frame - 1, 1, spot, Ease.EVEN) for frame, spot in others]
            place = self._place(first, jumps, self._ring_side / 2)
            drawn.append(self._overlay(f"ring{number}", frames, place))
        if self.way:
            place = self._place(*self.way, ARROW_EDGE * self._arrow_unit)
            drawn.append(self._overlay(f"cursor{number}", [0], place))
        return drawn

    def _overlay(self, name: str, frames: Sequence[int], place: str) -> str:
        picture = opened(f"{name}.png", "rgba", frames, self.fps)
        return f"format=gbrp[{name}below];{picture}[{name}];[{name}below][{name}]overlay={place}:format=gbrp"
