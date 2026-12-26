"""Puts pictures of any shape on one sheet, each with its number."""

from __future__ import annotations

import math
import subprocess
from collections.abc import Mapping
from pathlib import Path

from reelskit.delivery.stills import FORMATS
from reelskit.delivery.video_input import picture_input

COLUMNS = 5
TILE = 360
_DIGIT_WIDTH, _DIGIT_HEIGHT, _LINE = 16, 28, 4
_SEGMENTS = {
    "a": (0, 0, 16, 4),
    "b": (12, 0, 4, 16),
    "c": (12, 12, 4, 16),
    "d": (0, 24, 16, 4),
    "e": (0, 12, 4, 16),
    "f": (0, 0, 4, 16),
    "g": (0, 12, 16, 4),
}
_DIGITS = ("abcdef", "bc", "abged", "abgcd", "fgbc", "afgcd", "afgedc", "abc", "abcdefg", "abcdfg")


def _box(x: int, y: int, width: int, height: int, color: str) -> str:
    return f"drawbox={x}:{y}:{width}:{height}:{color}:fill"


def _number(number: int) -> str:
    """Draw a number from lines, because ffmpeg needs a font file for text."""
    digits, step = str(number), _DIGIT_WIDTH + 2 * _LINE
    boxes = [_box(0, 0, len(digits) * step + 2 * _LINE, _DIGIT_HEIGHT + 4 * _LINE, "black")]
    for index, digit in enumerate(digits):
        left, top = 2 * _LINE + index * step, 2 * _LINE
        boxes += [
            _box(left + x, top + y, width, height, "white")
            for x, y, width, height in (_SEGMENTS[segment] for segment in _DIGITS[int(digit)])
        ]
    return ",".join(boxes)


def _filters(numbers: list[int]) -> str:
    size = f"{TILE}:{TILE}"
    shape = f"scale={size}:force_original_aspect_ratio=decrease,format=yuv444p,pad={size}:-1:-1:0x202020,setsar=1"
    tiles = [f"[{index}:v]{shape},{_number(number)}[tile{index}]" for index, number in enumerate(numbers)]
    count, columns = len(numbers), min(COLUMNS, len(numbers))
    joined = "".join(f"[tile{index}]" for index in range(count)) + (f"concat=n={count}," if count > 1 else "")
    return ";".join([*tiles, f"{joined}tile={columns}x{math.ceil(count / columns)}:padding=8"])


def save_grid(pictures: Mapping[int, Path], out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    inputs = [argument for picture in pictures.values() for argument in picture_input(picture)]
    command = ["ffmpeg", "-v", "error", "-nostdin", "-y", *inputs, "-filter_complex", _filters(list(pictures))]
    command += [*FORMATS[out.suffix.lower()], "-frames:v", "1", "-update", "1", str(out)]
    result = subprocess.run(command, capture_output=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {result.stderr.decode('utf-8', 'replace').strip()[-600:]}")
