"""Give a clip its look: first a correction, which makes it fit the other clips, then a LUT.

Both work on RGB pictures of the clip alone, so the colors of the texts, the logo and the background stay as they are.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from reelskit.film.clip_chain import Filters
from reelskit.film.cube import read_cube
from reelskit.standards import (
    DISPLAY_GAMMA,
    HIGHLIGHT_START,
    MAX_COLOR_GAIN,
    MAX_CONTRAST,
    MAX_EXPOSURE_STOPS,
    MIDDLE_GRAY,
)

MIDDLE = MIDDLE_GRAY ** (1 / DISPLAY_GAMMA)
EXACT = "flags=bicubic+accurate_rnd+full_chroma_int+bitexact"


@dataclass(frozen=True, slots=True)
class Correction:
    """Change the colors of every clip from one file.

    ``exposure`` is in stops, so 1 doubles the light. ``contrast`` moves light and dark away from middle gray, or
    towards it below 1. ``red`` and ``blue`` multiply the light of their color, and green stays.
    """

    file: str
    exposure: float = 0
    contrast: float = 1
    red: float = 1
    blue: float = 1

    def __post_init__(self) -> None:
        if abs(self.exposure) > MAX_EXPOSURE_STOPS:
            raise ValueError(f"exposure must be from {-MAX_EXPOSURE_STOPS:g} to {MAX_EXPOSURE_STOPS:g} stops")
        limits = {"contrast": MAX_CONTRAST, "red": MAX_COLOR_GAIN, "blue": MAX_COLOR_GAIN}
        for name, limit in limits.items():
            if not 1 / limit <= getattr(self, name) <= limit:
                raise ValueError(f"{name} must be from {1 / limit:g} to {limit:g}, and 1 changes nothing")

    def _curve(self, gain: float) -> str:
        """Return the new value of one color for ``lutrgb``, where 1 is full light.

        A curve that would pass full light bends in the highlights and ends there, so no bright detail is cut off.
        """
        light = (2**self.exposure * gain) ** (1 / DISPLAY_GAMMA)
        highest = MIDDLE * (light / MIDDLE) ** self.contrast
        curve = f"{highest:.6f}*pow(val/maxval,{self.contrast:.6f})"
        if highest > 1:
            room = 1 - HIGHLIGHT_START
            over = f"(ld(0)-{HIGHLIGHT_START})/{room:.6f}"
            most = (highest - HIGHLIGHT_START) / room
            bend = f"{HIGHLIGHT_START}+{room:.6f}*ld(1)*(1+ld(1)/{most**2:.6f})/(1+ld(1))"
            curve = f"st(0,{curve});st(1,{over});if(gt(ld(1),0),{bend},ld(0))"
        return f"'maxval*({curve})'"

    def filter(self) -> str:
        curves = {"r": self._curve(self.red), "g": self._curve(1), "b": self._curve(self.blue)}
        return "lutrgb=" + ":".join(f"{color}={curve}" for color, curve in curves.items())


@dataclass(frozen=True, slots=True)
class Look:
    """What changes the colors of one clip. ``lut`` is the path of a ``.cube`` file."""

    correction: Correction | None = None
    lut: Path | None = None

    def steps(self, lut_name: str, matrix: str = "") -> Filters:
        """Return the filters, which read the LUT under a plain name from the folder where ffmpeg runs.

        ``matrix`` names the colors of a file that does not state them. Sixteen bits keep smooth areas smooth.
        """
        if self.correction is None and self.lut is None:
            return ()
        guess = f"in_color_matrix={matrix}:" if matrix else ""
        correction = [self.correction.filter()] if self.correction else []
        lut = [f"lut3d={lut_name}:interp=tetrahedral"] if self.lut else []
        return [f"scale={guess}{EXACT}", "format=gbrp16le", *correction, *lut]

    def save(self, file: Path) -> None:
        """Copy the LUT to the place where the filters look for it."""
        if self.lut is not None:
            read_cube(self.lut).save(file)


def look_at(file: Path, root: Path, corrections: Sequence[Correction], lut: str | None) -> Look:
    """Return the look of a clip. An empty ``lut`` stands for none."""
    own = (item for item in corrections if (root / item.file).resolve() == file.resolve())
    return Look(next(own, None), root / lut if lut else None)


def look_problems(root: Path, corrections: Sequence[Correction], lut: str | None) -> list[str]:
    """Return what is wrong with the files that ``corrections`` and ``lut`` name."""
    counted = Counter(item.file for item in corrections)
    problems = [f"corrections: {file} is there {count} times, keep one" for file, count in counted.items() if count > 1]
    problems += [f"corrections: missing file {file}" for file in counted if not (root / file).is_file()]
    return problems + lut_problems(root, lut)


def lut_problems(root: Path, lut: str | None) -> list[str]:
    if not lut:
        return []
    if not (root / lut).is_file():
        return [f"missing LUT file: {lut} (put it in work/assets/luts)"]
    try:
        read_cube(root / lut)
    except ValueError as error:
        return [str(error)]
    return []
