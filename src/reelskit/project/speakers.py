"""Checks that the captions of different people can be told apart."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from itertools import combinations
from math import dist

from reelskit.project.captions import Caption, Speaker, speakers_of
from reelskit.project.theme import contrast
from reelskit.standards import MIN_LARGE_TEXT_CONTRAST, MIN_SPEAKER_DIFFERENCE

_LMS = ((0.4122, 0.5363, 0.0514), (0.2119, 0.6807, 0.1074), (0.0883, 0.2817, 0.6300))
_LAB = ((0.2105, 0.7936, -0.0041), (1.9780, -2.4286, 0.4506), (0.0259, 0.7828, -0.8087))


def _oklab(color: str) -> list[float]:
    """Return a color in OKLab, where equal distances look about equally different."""
    levels = [int(color[place : place + 2], 16) / 255 for place in (1, 3, 5)]
    linear = [level / 12.92 if level <= 0.04045 else ((level + 0.055) / 1.055) ** 2.4 for level in levels]
    cones = [sum(w * v for w, v in zip(row, linear, strict=True)) ** (1 / 3) for row in _LMS]
    return [sum(w * v for w, v in zip(row, cones, strict=True)) for row in _LAB]


def speaker_notes(captions: Sequence[Caption], written: Mapping[str, Speaker], background: str | None) -> list[str]:
    """Name speakers whose colors look alike, or are hard to read on the background."""
    colors = {name: speaker.color or "" for name, speaker in speakers_of(captions, written).items()}
    notes = [
        f"speakers {one} and {other} have colors that look alike, change color of one"
        for one, other in combinations(colors, 2)
        if dist(_oklab(colors[one]), _oklab(colors[other])) < MIN_SPEAKER_DIFFERENCE
    ]
    if background is None:
        return notes
    for name, color in colors.items():
        if (found := contrast(color, background)) < MIN_LARGE_TEXT_CONTRAST:
            limit = f"less than {MIN_LARGE_TEXT_CONTRAST:g}:1"
            notes.append(f"the color of speaker {name} has a contrast of {found:.1f}:1 on the background, {limit}")
    return notes
