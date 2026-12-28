"""Outline, shadow and plate that keep the letters of a text film readable over any picture."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from reelskit.standards import MAX_OUTLINE_PX, MAX_PLATE_PADDING_PX, MAX_SHADOW_PX

_HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")


def is_hex_color(value: str) -> bool:
    return _HEX_COLOR.match(value) is not None


def _check(kind: str, color: str, opacity: float) -> None:
    if not is_hex_color(color):
        raise ValueError(f"invalid {kind} color: {color}")
    if not 0 < opacity <= 1:
        raise ValueError(f"{kind} opacity is {opacity:g}, it must be above 0 and at most 1")


@dataclass(frozen=True, slots=True)
class Outline:
    """Line around every letter."""

    color: str = "#000000"
    width: int = 4
    opacity: float = 1

    def __post_init__(self) -> None:
        _check("outline", self.color, self.opacity)
        if not 1 <= self.width <= MAX_OUTLINE_PX:
            raise ValueError(f"outline width is {self.width}, it must be from 1 to {MAX_OUTLINE_PX} px")

    def grown(self, factor: float) -> Outline:
        return replace(self, width=max(round(self.width * factor), 1))


@dataclass(frozen=True, slots=True)
class Shadow:
    """Copy of the letters behind them, moved by ``x`` to the right and by ``y`` down."""

    color: str = "#000000"
    x: int = 4
    y: int = 4
    opacity: float = 0.6

    def __post_init__(self) -> None:
        _check("shadow", self.color, self.opacity)
        if max(abs(self.x), abs(self.y)) > MAX_SHADOW_PX:
            raise ValueError(f"shadow x and y must be from -{MAX_SHADOW_PX} to {MAX_SHADOW_PX} px")

    def grown(self, factor: float) -> Shadow:
        return replace(self, x=round(self.x * factor), y=round(self.y * factor))


@dataclass(frozen=True, slots=True)
class Plate:
    """Rectangle behind each line, as wide as the line and ``padding`` px more on every side."""

    color: str = "#000000"
    opacity: float = 0.6
    padding: int = 24

    def __post_init__(self) -> None:
        _check("plate", self.color, self.opacity)
        if not 0 <= self.padding <= MAX_PLATE_PADDING_PX:
            raise ValueError(f"plate padding is {self.padding}, it must be from 0 to {MAX_PLATE_PADDING_PX} px")

    def grown(self, factor: float) -> Plate:
        return replace(self, padding=round(self.padding * factor))
