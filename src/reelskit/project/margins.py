from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from reelskit.standards import LAYOUT_SIZE, SAFE_MARGIN


@dataclass(frozen=True, slots=True)
class Element:
    name: str
    x: float
    width: float

    def __post_init__(self) -> None:
        if self.width < 0:
            raise ValueError(f"{self.name}: width cannot be negative")


def violations(elements: Iterable[Element], margin: int = SAFE_MARGIN) -> list[str]:
    """List elements that leave the safe area, which allows for phones cropping the frame edges."""
    left_limit, right_limit = margin, LAYOUT_SIZE[0] - margin
    problems: list[str] = []
    for element in elements:
        left, right = element.x, element.x + element.width
        if left < left_limit:
            problems.append(f"{element.name}: left edge at {left:g} px, minimum is {left_limit} px")
        if right > right_limit:
            problems.append(f"{element.name}: right edge at {right:g} px, maximum is {right_limit} px")
    return problems
