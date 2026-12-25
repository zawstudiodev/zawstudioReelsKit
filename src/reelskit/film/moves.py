"""Numbers that change with the frames of a scene. ffmpeg and the code use the same formula."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Move:
    """A change that begins after the frame ``start`` and is complete ``frames`` later."""

    start: int
    frames: int
    change: float

    def at(self, frame: int) -> float:
        done = min(max((frame - self.start) / self.frames, 0), 1)
        return self.change * done * done * (3 - 2 * done)

    def expression(self, fps: int) -> str:
        done = f"st(0,clip((t*{fps}-{self.start})/{self.frames},0,1))"
        return f"{self.change:+.4f}*{done}*ld(0)*(3-2*ld(0))"


@dataclass(frozen=True, slots=True)
class Track:
    """A number with its changes, which start and stop softly."""

    value: float
    moves: tuple[Move, ...] = ()

    def at(self, frame: int) -> float:
        return self.value + sum(move.at(frame) for move in self.moves)

    def expression(self, fps: int) -> str:
        """Return the number for ffmpeg. It uses the time ``t``, because ``n`` counts from 0 or 1 in other versions."""
        return f"({self.value:.4f}{''.join(move.expression(fps) for move in self.moves)})"
