"""One rule for the size and reading time of texts, in text films and in animated films."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from reelskit.project.captions import speed_for
from reelskit.standards import LAYOUT_SIZE, MIN_VIEW_TEXT_SIZE


@dataclass(frozen=True, slots=True)
class ShownText:
    """One text with its size in layout pixels and the time that it stays fully visible, when it is known."""

    name: str
    text: str
    size: float
    shown_s: float | None


def problems(texts: Sequence[ShownText], frame: tuple[int, int]) -> list[str]:
    """Return texts that are too small for a phone or leave before most people can read them."""
    smallest = MIN_VIEW_TEXT_SIZE * min(frame) / min(LAYOUT_SIZE)
    speed = speed_for([item.text for item in texts])
    found = []
    for item in texts:
        if round(item.size, 1) < round(smallest, 1):
            size = f"text of {item.size:.0f} px is too small to read on a phone, use at least {smallest:.0f} px"
            found.append(f"{item.name}: {size}")
        length = len(" ".join(item.text.split()))
        if item.shown_s is not None and length / speed > item.shown_s + 1e-9:
            found.append(
                f"{item.name}: {length} characters in {item.shown_s:.1f} s, needs about {length / speed:.1f} s"
            )
    return found
