"""The people who speak in the captions of a film: their names, their colors and the checks of the colors."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from itertools import combinations
from math import sumprod

from reelskit.project.theme import color_distance, linear_levels
from reelskit.standards import MIN_TEXT_CONTRAST, SPEAKER_COLOR_DISTANCE

SIDES = ("left", "right")
COLORS = ("#FFFFFF", "#00FFFF", "#FFFF00", "#00FF00")
TEXT_COLOR = "#FFFFFF"
OUTLINE_COLOR = "#14120F"
_HEX_COLOR = re.compile(r"#[0-9A-Fa-f]{6}")
_IDENTIFIER = re.compile(r"[A-Za-z0-9_-]+")
_LUMINANCE = (0.2126, 0.7152, 0.0722)


@dataclass(frozen=True, slots=True)
class Speaker:
    """One person. Without a color or a side their captions look like all the others."""

    name: str
    color: str | None = None
    side: str | None = None

    def __post_init__(self) -> None:
        if not self.name.strip() or len(self.name.splitlines()) > 1:
            raise ValueError("name must be one line of text")
        if self.color is not None and not _HEX_COLOR.fullmatch(self.color):
            raise ValueError(f"invalid color: {self.color}, write it as #RRGGBB")
        if self.side is not None and self.side not in SIDES:
            raise ValueError(f"unknown side '{self.side}', use one of: {', '.join(SIDES)}")


def key_problem(key: str) -> str:
    """Say why a key cannot name a speaker. It becomes a part of a CSS class."""
    return "" if _IDENTIFIER.fullmatch(key) else f"the key '{key}' may have only letters from a to z, digits, - and _"


def new_key(name: str, taken: Collection[str]) -> str:
    """Return a short key for a name, ``lukasz-zak`` for ``Łukasz Żak``."""
    letters = unicodedata.normalize("NFKD", name.lower().replace("ł", "l")).encode("ascii", "ignore").decode()
    key = re.sub(r"[^a-z0-9]+", "-", letters).strip("-") or "speaker"
    return next(option for option in (key, *(f"{key}-{n}" for n in range(2, len(taken) + 3))) if option not in taken)


def free_color(speakers: Collection[Speaker]) -> str | None:
    """Return the first ready color that nobody has. After four people there is none."""
    used = {speaker.color.upper() for speaker in speakers if speaker.color}
    return next((color for color in COLORS if color not in used), None)


def contrast(first: str, second: str) -> float:
    """Return the contrast ratio of two colors from https://www.w3.org/TR/WCAG22/#dfn-contrast-ratio."""
    dark, light = sorted(sumprod(_LUMINANCE, linear_levels(color)) for color in (first, second))
    return (light + 0.05) / (dark + 0.05)


def color_problems(speakers: Mapping[str, Speaker], default: str, behind: tuple[str, str] | None) -> list[str]:
    """Compare the colors with each other and with the color ``behind`` the letters, given with its name."""
    people = [(key, speaker.color or default) for key, speaker in speakers.items()]
    problems = [
        f"speakers {key} and {other} have almost the same color, {color} and {second}: "
        "choose colors that a viewer can tell apart"
        for (key, color), (other, second) in combinations(people, 2)
        if color_distance(color, second) < SPEAKER_COLOR_DISTANCE
    ]
    background, place = behind or ("", "")
    return problems + [
        f"speaker {key}: {color} is hard to read on {place} {background}, "
        f"the contrast is {contrast(color, background):.1f} and text needs {MIN_TEXT_CONTRAST:g}"
        for key, color in people
        if background and contrast(color, background) < MIN_TEXT_CONTRAST
    ]
