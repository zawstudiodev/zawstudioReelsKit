"""The playback speed of a clip, constant or a ramp between points."""

from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import pairwise

from reelskit.standards import MAX_CLIP_SPEED, MIN_CLIP_SPEED

TEMPO_DELAY = 1024
TEMPO_LIMIT = 2
_SHAPE = "speed must be a number or points such as [[0, 1], [1.2, 4]] of seconds in the scene and speed"


@dataclass(frozen=True, slots=True)
class Piece:
    """Part of the curve. ``at`` and ``length`` are seconds of the scene, ``start`` and ``span`` of the video."""

    at: float
    length: float
    start: float
    span: float
    first: float
    last: float

    @property
    def is_constant(self) -> bool:
        return math.isclose(self.first, self.last)


@dataclass(frozen=True, slots=True)
class Speed:
    """The speed changes evenly between two points and stays the same before the first and after the last one."""

    points: tuple[tuple[float, float], ...] = ((0.0, 1.0),)

    @property
    def is_normal(self) -> bool:
        return all(speed == 1 for _, speed in self.points)

    @property
    def lowest(self) -> float:
        return min(speed for _, speed in self.points)

    def pieces(self, length: float) -> list[Piece]:
        """Return the pieces that fill the first ``length`` seconds of the scene."""
        points = [(0.0, self.points[0][1]), *self.points] if self.points[0][0] > 0 else list(self.points)
        points.append((max(length, points[-1][0]), points[-1][1]))
        found: list[Piece] = []
        used = 0.0
        for (begin, first), (end, last) in pairwise(points):
            if begin >= length or end <= begin:
                continue
            if end > length:
                last = first + (last - first) * (length - begin) / (end - begin)
                end = length
            span = (first + last) / 2 * (end - begin)
            found.append(Piece(begin, end - begin, used, span, first, last))
            used += span
        return found

    def source(self, length: float) -> float:
        """Return how many seconds of the video the first ``length`` seconds of the scene show."""
        return sum(piece.span for piece in self.pieces(length))

    def output(self, second: float, length: float) -> float:
        """Return the second of the scene that shows this second of the video, counted from ``from_s``."""
        if second <= 0:
            return second / self.points[0][1]
        pieces = self.pieces(length)
        for piece in pieces:
            if second <= piece.start + piece.span:
                done = second - piece.start
                if piece.is_constant:
                    return piece.at + done / piece.first
                rate = (piece.last - piece.first) / piece.length
                return piece.at + (math.sqrt(max(piece.first**2 + 2 * rate * done, 0)) - piece.first) / rate
        end = pieces[-1]
        return end.at + end.length + (second - end.start - end.span) / end.last

    def expression(self, second: str, length: float) -> str:
        """Return ``output`` as an expression of ffmpeg, a flat sum that needs no nesting for many points."""
        pieces = self.pieces(length)
        terms = [f"min({second},0)/{self.points[0][1]:.6f}"]
        for piece in pieces:
            done = f"clip({second}-{piece.start:.6f},0,{piece.span:.6f})"
            if piece.is_constant:
                terms.append(f"{done}/{piece.first:.6f}")
            else:
                rate = (piece.last - piece.first) / piece.length
                root = f"sqrt({piece.first**2:.6f}+{2 * rate:.6f}*{done})"
                terms.append(f"({root}-{piece.first:.6f})/{rate:.6f}")
        end = pieces[-1]
        terms.append(f"max({second}-{end.start + end.span:.6f},0)/{end.last:.6f}")
        return "+".join(terms)


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(_SHAPE)
    return float(value)


def speed_of(value: object) -> Speed:
    """Read the field ``speed`` of a clip."""
    if isinstance(value, list | tuple):
        if not value or not all(isinstance(point, list | tuple) and len(point) == 2 for point in value):
            raise ValueError(_SHAPE)
        points = tuple((_number(at), _number(speed)) for at, speed in value)
    else:
        points = ((0.0, _number(value)),)
    if points[0][0] < 0 or any(after[0] <= before[0] for before, after in pairwise(points)):
        raise ValueError("the times of speed must be 0 or more and grow from point to point")
    if not all(MIN_CLIP_SPEED <= speed <= MAX_CLIP_SPEED for _, speed in points):
        raise ValueError(f"speed must be from {MIN_CLIP_SPEED:g} to {MAX_CLIP_SPEED:g}")
    return Speed(points)


def tempo(speed: float) -> tuple[int, list[str]]:
    """Return the filters for another speed without another pitch, and how many samples they play too early."""
    if speed == 1:
        return 0, []
    steps = 1 if 1 / TEMPO_LIMIT <= speed <= TEMPO_LIMIT else 2
    factor = speed ** (1 / steps)
    return round(sum(TEMPO_DELAY * factor**step for step in range(steps))), [f"atempo={factor:.9f}"] * steps
