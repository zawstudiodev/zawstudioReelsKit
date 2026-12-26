"""Outline, shadow and plate, which keep a text apart from the picture behind it."""

from __future__ import annotations

from dataclasses import dataclass, replace

from reelskit.film.colors import is_hex_color
from reelskit.standards import MAX_OUTLINE, MAX_PLATE_PADDING, MAX_SHADOW_SHIFT

OUTLINE_WIDTH = 0.05
SHADOW_SHIFT = 0.05
PLATE_PADDING = 0.35
ACCENT_ROOM = 0.25
PLATE_OPACITY = 0.6
SHADOW_OPACITY = 0.6


def _check(color: str, opacity: float) -> None:
    if not is_hex_color(color):
        raise ValueError(f"invalid color: {color}")
    if not 0 < opacity <= 1:
        raise ValueError(f"opacity is {opacity:g}, it must be above 0 and at most 1")


def _check_length(name: str, value: int | None, lowest: int, highest: int) -> None:
    if value is not None and not lowest <= value <= highest:
        raise ValueError(f"{name} is {value}, it must be from {lowest} to {highest} px")


def _grown(value: int | None, factor: float) -> int | None:
    return None if value is None else round(value * factor)


def _paint(color: str, opacity: float) -> str:
    return f"0x{color.removeprefix('#')}@{opacity:g}"


@dataclass(frozen=True, slots=True, kw_only=True)
class Outline:
    """Line around every letter. Its default width follows the size of the text."""

    color: str = "#000000"
    width: int | None = None
    opacity: float = 1

    def __post_init__(self) -> None:
        _check(self.color, self.opacity)
        _check_length("width", self.width, 1, MAX_OUTLINE)

    def options(self, size: int) -> str:
        width = max(round(size * OUTLINE_WIDTH), 1) if self.width is None else self.width
        return f":borderw={width}:bordercolor={_paint(self.color, self.opacity)}"

    def grown(self, factor: float) -> Outline:
        return replace(self, width=None if self.width is None else max(round(self.width * factor), 1))


@dataclass(frozen=True, slots=True, kw_only=True)
class Shadow:
    """Copy of the letters behind them, moved right by ``x`` and down by ``y``. The defaults follow the text size."""

    color: str = "#000000"
    x: int | None = None
    y: int | None = None
    opacity: float = SHADOW_OPACITY

    def __post_init__(self) -> None:
        _check(self.color, self.opacity)
        for name, value in (("x", self.x), ("y", self.y)):
            _check_length(name, value, -MAX_SHADOW_SHIFT, MAX_SHADOW_SHIFT)

    def options(self, size: int) -> str:
        x, y = (round(size * SHADOW_SHIFT) if value is None else value for value in (self.x, self.y))
        return f":shadowx={x}:shadowy={y}:shadowcolor={_paint(self.color, self.opacity)}"

    def grown(self, factor: float) -> Shadow:
        return replace(self, x=_grown(self.x, factor), y=_grown(self.y, factor))


@dataclass(frozen=True, slots=True, kw_only=True)
class Plate:
    """One rectangle behind all lines of a text, as wide as the widest of them."""

    color: str = "#000000"
    padding: int | None = None
    opacity: float = PLATE_OPACITY

    def __post_init__(self) -> None:
        _check(self.color, self.opacity)
        _check_length("padding", self.padding, 0, MAX_PLATE_PADDING)

    def reach(self, size: int) -> tuple[int, int]:
        """Return how far the plate goes beside the letters, and above and below them.

        Accents and the tails of letters stand out of a line of capitals, so they always get their room.
        """
        side = round(size * PLATE_PADDING) if self.padding is None else self.padding
        return side, max(side, round(size * ACCENT_ROOM))

    def options(self, size: int, height: int) -> str:
        side, above = self.reach(size)
        color = _paint(self.color, self.opacity)
        return f":box=1:boxcolor={color}:boxborderw={above}|{side}:boxh={height - 2 * above}"

    def grown(self, factor: float) -> Plate:
        return replace(self, padding=_grown(self.padding, factor))
