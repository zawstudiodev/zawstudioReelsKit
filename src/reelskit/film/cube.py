"""Reads a LUT, a table of colors in a ``.cube`` file, and says what is wrong with it before ffmpeg stops at it.

Only a 3D table from black (0) to white (1) counts. ffmpeg gets a clean copy, so it reads the same as this module.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

SIZES = range(2, 257)
EXPORT = "Export it again as a 3D LUT in the .cube format for BT.709 (Rec.709) video"
_LIMITS = {"DOMAIN_MIN": [0.0] * 3, "DOMAIN_MAX": [1.0] * 3, "LUT_3D_INPUT_RANGE": [0.0, 1.0]}


@dataclass(frozen=True, slots=True)
class Cube:
    """A table with ``size`` steps for each of red, green and blue. Red changes first from row to row."""

    size: int
    rows: tuple[str, ...]

    def save(self, file: Path) -> None:
        file.write_text("\n".join([f"LUT_3D_SIZE {self.size}", *self.rows, ""]), encoding="ascii")


def _numbers(words: Sequence[str]) -> list[float]:
    try:
        return [float(word) for word in words]
    except ValueError:
        return []


def _lines(file: Path) -> Iterator[tuple[int, list[str]]]:
    text = file.read_text(encoding="utf-8-sig", errors="replace")
    for number, line in enumerate(text.splitlines(), start=1):
        words = line.split()
        if words and not words[0].startswith("#") and words[0] != "TITLE":
            yield number, words


def _size(words: Sequence[str]) -> int:
    size = int(words[1]) if len(words) == 2 and words[1].isdecimal() else 0
    if size not in SIZES:
        raise ValueError(f"LUT_3D_SIZE must be from {SIZES[0]} to {SIZES[-1]}")
    return size


@lru_cache(maxsize=2)
def _read(file: Path, _changed_ns: int) -> Cube:
    size, rows = 0, []
    for number, words in _lines(file):
        name, *values = words
        numbers = _numbers(words)
        if len(numbers) == 3 and all(map(math.isfinite, numbers)):
            rows.append(" ".join(words))
        elif name == "LUT_3D_SIZE":
            size = _size(words)
        elif name == "LUT_1D_SIZE":
            raise ValueError("a 1D table (LUT_1D_SIZE) is not supported")
        elif name not in _LIMITS:
            raise ValueError(f"line {number} is unknown: {' '.join(words)[:40]}")
        elif _numbers(values) != _LIMITS[name]:
            raise ValueError(f"line {number} asks for colors outside 0 to 1: {' '.join(words)[:40]}")
    if not size:
        raise ValueError("it has no LUT_3D_SIZE")
    if len(rows) != size**3:
        raise ValueError(f"it has {len(rows)} colors, but a LUT of the size {size} needs {size**3}")
    return Cube(size, tuple(rows))


def read_cube(file: Path) -> Cube:
    """Read a LUT or raise a ValueError with the name of the file and the reason.

    Many clips share one LUT, and a large one takes about half a second to read.
    """
    try:
        return _read(file, file.stat().st_mtime_ns)
    except ValueError as error:
        raise ValueError(f"cannot use the LUT {file.name}: {error}. {EXPORT}") from None
