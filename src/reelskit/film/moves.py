"""Numbers that change with the frames of a scene. ffmpeg and the code use the same formula."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from enum import Enum
from itertools import pairwise
from math import isclose


class Ease(Enum):
    """How a move begins and ends: slowly, at one speed all the way, or at the speed of the moves next to it."""

    SOFT = "soft"
    EVEN = "even"
    FLOWING = "flowing"


@dataclass(frozen=True, slots=True)
class Move:
    """A change that begins after the frame ``start`` and is complete ``frames`` later.

    ``enter`` and ``leave`` are the speeds at its ends, each as the change that it would make in the whole move. Between
    them the speed changes as in a cubic Hermite spline. Two zeros give a soft start and a soft end.
    """

    start: float
    frames: float
    change: float
    enter: float = 0
    leave: float = 0

    @property
    def _factors(self) -> tuple[float, float, float]:
        """Return the factors of the done share, of its square and of its cube."""
        faster, slower = self.change - self.enter, self.change - self.leave
        return self.enter, 2 * faster + slower, -faster - slower

    def at(self, frame: float) -> float:
        done = min(max((frame - self.start) / self.frames, 0), 1)
        first, second, third = self._factors
        return done * (first + done * (second + done * third))

    def expression(self, frame: str) -> str:
        done = f"st(0,clip(({frame}-{self.start:.9g})/{self.frames:.9g},0,1))"
        first, second, third = self._factors
        if not second and not third:
            return f"{first:+.6f}*{done}"
        return f"+{done}*({first:.6f}+ld(0)*({second:.6f}+ld(0)*{third:.6f}))"


@dataclass(frozen=True, slots=True)
class Track:
    """A number with its changes."""

    value: float
    moves: tuple[Move, ...] = ()

    def at(self, frame: float) -> float:
        return self.value + sum(move.at(frame) for move in self.moves)

    def expression(self, frame: str) -> str:
        """Return the number for ffmpeg. ``frame`` is what counts the frames from 0 in the filter that gets it."""
        return f"({self.value:.6f}{''.join(move.expression(frame) for move in self.moves)})"


@dataclass(frozen=True, slots=True)
class Step[T]:
    """The next state of something, which it reaches ``frames`` after the frame ``start``."""

    start: float
    frames: float
    state: T
    ease: Ease = Ease.SOFT


def _shared_speed(before: Move, after: Move) -> float:
    """Return the change in one frame where two moves meet, by the method of Fritsch and Butland.

    It is 0 where the value turns, rests or waits, so it never goes further than the states of the steps.
    """
    if before.change * after.change <= 0 or not isclose(before.start + before.frames, after.start, abs_tol=1e-6):
        return 0
    first, second = 2 * after.frames + before.frames, after.frames + 2 * before.frames
    return (first + second) / (first * before.frames / before.change + second * after.frames / after.change)


def _flowing(moves: Sequence[Move]) -> list[Move]:
    """Let moves that follow each other pass on their speed. The first one starts softly, and the last one ends so."""
    if not moves:
        return []
    speeds = [0, *(_shared_speed(*pair) for pair in pairwise(moves)), 0]
    return [
        replace(move, enter=enter * move.frames, leave=leave * move.frames)
        for move, (enter, leave) in zip(moves, pairwise(speeds), strict=True)
    ]


def track(values: Sequence[float], steps: Iterable[Step[object]]) -> Track:
    """Join the first value and the value after every step."""
    moves: dict[Ease, list[Move]] = {ease: [] for ease in Ease}
    for step, (old, new) in zip(steps, pairwise(values), strict=True):
        speed = new - old if step.ease is Ease.EVEN else 0
        moves[step.ease].append(Move(step.start, step.frames, new - old, speed, speed))
    joined = [*moves[Ease.SOFT], *moves[Ease.EVEN], *_flowing(moves[Ease.FLOWING])]
    return Track(values[0], tuple(move for move in joined if move.change))


def shown_steps[T](first: T, steps: Iterable[Step[T]], count: int) -> tuple[T, list[Step[T]]]:
    """Return the state at the first of ``count`` frames and the steps that are not over before it."""
    shown: list[Step[T]] = []
    for step in steps:
        if step.start + step.frames <= 0:
            first = step.state
        elif step.start < count:
            shown.append(step)
    return first, shown
