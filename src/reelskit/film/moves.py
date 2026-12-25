"""Numbers that change with the frames of a scene. ffmpeg and the code use the same formula."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import pairwise


@dataclass(frozen=True, slots=True)
class Move:
    """A change that begins after the frame ``start`` and is complete ``frames`` later. A soft one starts slowly."""

    start: float
    frames: float
    change: float
    is_soft: bool = True

    def at(self, frame: int) -> float:
        done = min(max((frame - self.start) / self.frames, 0), 1)
        return self.change * (done * done * (3 - 2 * done) if self.is_soft else done)

    def expression(self, frame: str) -> str:
        done = f"st(0,clip(({frame}-{self.start:.9g})/{self.frames:.9g},0,1))"
        return f"{self.change:+.6f}*{done}{'*ld(0)*(3-2*ld(0))' if self.is_soft else ''}"


@dataclass(frozen=True, slots=True)
class Track:
    """A number with its changes."""

    value: float
    moves: tuple[Move, ...] = ()

    def at(self, frame: int) -> float:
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
    is_soft: bool = True


def track(values: Sequence[float], steps: Iterable[Step[object]]) -> Track:
    """Join the first value and the value after every step."""
    changes = zip(steps, pairwise(values), strict=True)
    moves = (Move(step.start, step.frames, new - old, step.is_soft) for step, (old, new) in changes if new != old)
    return Track(values[0], tuple(moves))


def shown_steps[T](first: T, steps: Iterable[Step[T]], count: int) -> tuple[T, list[Step[T]]]:
    """Return the state at the first of ``count`` frames and the steps that are not over before it."""
    shown: list[Step[T]] = []
    for step in steps:
        if step.start + step.frames <= 0:
            first = step.state
        elif step.start < count:
            shown.append(step)
    return first, shown
