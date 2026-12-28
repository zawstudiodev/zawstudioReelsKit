"""Draws moments of an animated film twice, in two browsers and two orders, and compares the pictures."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from reelskit.delivery.runner import run_ffmpeg
from reelskit.motion.render import CHUNK_FRAMES, drawn_in
from reelskit.motion.spec import MotionSpec
from reelskit.standards import (
    VERIFY_GPU_LEVELS,
    VERIFY_GPU_PIXEL_SHARE,
    VERIFY_JOINS,
    VERIFY_SCALE,
    VERIFY_SPREAD,
)
from reelskit.work_folder import work_folder


@dataclass(frozen=True, slots=True)
class Comparison:
    """``first_different`` is a moment in seconds. ``small`` holds the moments with a difference that passed."""

    moments: tuple[float, ...]
    first_different: float | None
    small: tuple[float, ...]
    picture: Path | None = None


def _spread(values: Sequence[int], count: int) -> list[int]:
    if len(values) <= count:
        return list(values)
    return [values[round(index * (len(values) - 1) / (count - 1))] for index in range(count)]


def chosen_frames(total: int) -> list[int]:
    """Return frames on both sides of the joins between the workers of a render, and some spread over the film."""
    joins = _spread(range(CHUNK_FRAMES, total, CHUNK_FRAMES), VERIFY_JOINS)
    beside = [frame for join in joins for frame in (join - 1, join)]
    return sorted({*beside, *_spread(range(total), VERIFY_SPREAD)})


def _outside(picture: Any, other: Any) -> Any:
    """Return how far each pixel of ``other`` is from all colors of the same pixel and its neighbours in ``picture``."""
    import numpy

    height, width = picture.shape[:2]
    padded = numpy.pad(picture, ((1, 1), (1, 1), (0, 0)), mode="edge")
    lowest, highest = picture.copy(), picture.copy()
    for y in range(3):
        for x in range(3):
            moved = padded[y : y + height, x : x + width]
            numpy.minimum(lowest, moved, out=lowest)
            numpy.maximum(highest, moved, out=highest)
    return numpy.maximum(lowest - other, other - highest).max(axis=2)


def differs(first: Any, second: Any) -> str:
    """Compare two pictures of height, width and three channels: "same", "small" or "different".

    Chrome draws the soft edges of moving letters a little differently from time to time. Such a pixel still has a
    color of its neighbourhood in the other picture, so only a pixel without one counts.
    """
    import numpy

    if numpy.array_equal(first, second):
        return "same"
    one, two = first.astype(numpy.int16), second.astype(numpy.int16)
    clear = numpy.count_nonzero(numpy.maximum(_outside(one, two), _outside(two, one)) > VERIFY_GPU_LEVELS)
    return "small" if clear <= VERIFY_GPU_PIXEL_SHARE * one.shape[0] * one.shape[1] else "different"


def _pixels(picture: bytes) -> Any:
    import numpy

    width, height = (int.from_bytes(picture[start : start + 4]) for start in (16, 20))
    source = ("-f", "image2pipe", "-c:v", "png", "-i", "-")
    pixels = run_ffmpeg(*source, "-f", "rawvideo", "-pix_fmt", "rgb24", "-", data=picture)
    return numpy.frombuffer(pixels, numpy.uint8).reshape(height, width, 3)


def save_difference(first: bytes, second: bytes, out: Path) -> Path:
    """Save both pictures side by side, and their difference made much brighter."""
    out.parent.mkdir(parents=True, exist_ok=True)
    with work_folder("reels-verify-") as folder:
        (folder / "first.png").write_bytes(first)
        (folder / "second.png").write_bytes(second)
        graph = "[0]format=rgb24,split[a][c];[1]format=rgb24,split[b][d];[c][d]blend=all_mode=difference,"
        graph += "lutrgb=r=val*8:g=val*8:b=val*8[e];[a][b][e]hstack=3"
        inputs = ("-i", "first.png", "-i", "second.png")
        run_ffmpeg(*inputs, "-filter_complex", graph, "-frames:v", "1", "-update", "1", out.absolute(), folder=folder)
    return out


def compare(spec: MotionSpec, root: Path, out: Path) -> Comparison:
    total = round(spec.duration * spec.fps)
    moments = [frame / spec.fps for frame in chosen_frames(total)]
    first, second = drawn_in(spec, root, [moments, moments[::-1]], VERIFY_SCALE)
    small, different = [], None
    for moment in moments:
        if first[moment] == second[moment]:
            continue
        result = differs(_pixels(first[moment]), _pixels(second[moment]))
        if result == "small":
            small.append(moment)
        elif result == "different":
            different = moment
            break
    picture = None if different is None else save_difference(first[different], second[different], out)
    return Comparison(tuple(moments), different, tuple(small), picture)
