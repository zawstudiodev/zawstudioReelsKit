"""The camera of a clip. It moves over the picture and zooms, but it never shows anything outside of it."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import NamedTuple

from reelskit.film.clip_layout import Window
from reelskit.film.clip_window import SCALE_FLAGS, SlotView
from reelskit.film.moves import Step, track


class Aim(NamedTuple):
    """Point that the camera looks at, as shares of the width and the height. ``zoom`` 1 is the widest view."""

    x: float
    y: float
    zoom: float = 1


def filling(window: Window, ratio: float) -> tuple[float, float]:
    """Return which share of the width and the height of a picture fills the window without a zoom."""
    return min(window.w / (window.h * ratio), 1), min(window.h * ratio / window.w, 1)


def visible(aim: Aim, window: Window, ratio: float) -> tuple[float, float, float]:
    """Return the left and the top edge of the view and its size, all as shares of the picture.

    The point comes as near to the aim of the window as the edges of the picture allow.
    """
    wide, high = filling(window, ratio)
    size = 1 / aim.zoom
    below = (window.aim - window.y) / window.h
    left = min(max(aim.x - wide * size / 2, 0), 1 - wide * size)
    top = min(max(aim.y - below * high * size, 0), 1 - high * size)
    return left, top, size


def shown_height(aim: Aim, window: Window, ratio: float) -> int:
    """Return where the point of the camera is in the frame."""
    _, top, size = visible(aim, window, ratio)
    return round(window.y + (aim.y - top) / (filling(window, ratio)[1] * size) * window.h)


@dataclass(frozen=True, slots=True)
class Camera:
    """Way of the camera through one scene."""

    first: Aim
    steps: tuple[Step[Aim], ...] = ()

    def _steps(self, view: SlotView) -> Iterator[Step[tuple[Aim, Window]]]:
        """Join the moves of the camera with those of the slot. Every state holds the aim and the window after it."""
        aim, window = self.first, view.windows[0]
        moves: list[Step[Aim] | Step[Window]] = [*self.steps, *view.steps]
        for step in sorted(moves, key=lambda step: step.start):
            if isinstance(step.state, Window):
                window = step.state
            else:
                aim = step.state
            yield Step(step.start, step.frames, (aim, window), step.is_soft)

    def filters(self, view: SlotView, ratio: float) -> list[str]:
        """Return the filters that bring the view to the top left corner, as large as the slot needs it.

        The limits repeat the ones of ``visible``, because the slot can change its shape during a move of the camera.
        The filter ``perspective`` reads between the pixels, so a slow move does not jump. It counts from 1.
        """
        steps = list(self._steps(view))
        views = [visible(*state, ratio) for state in [(self.first, view.windows[0]), *(step.state for step in steps)]]
        left, top, size = (track(values, steps).expression("(on-1)") for values in zip(*views, strict=True))
        w, h = (view.side(name).expression("(on-1)") for name in "wh")
        across = f"min(max({left},0),1-min({w}/({h}*{ratio:.6f}),1)*ld(1))"
        down = f"min(max({top},0),1-min({h}*{ratio:.6f}/{w},1)*ld(1))"
        near_x, near_y = f"'st(1,{size});W*{across}'", f"'st(1,{size});H*{down}'"
        far_x, far_y = f"'st(1,{size});W*({across}+ld(1))'", f"'st(1,{size});H*({down}+ld(1))'"
        corners = f"x0={near_x}:y0={near_y}:x1={far_x}:y1={near_y}:x2={near_x}:y2={far_y}:x3={far_x}:y3={far_y}"
        move = f"perspective={corners}:interpolation=cubic:sense=source:eval=frame"
        return [f"scale=flags={SCALE_FLAGS}", "format=gbrp", move]
