"""Measures the start of a finished film. Every number here comes from its pictures or its sound."""

from __future__ import annotations

import itertools
import math
import statistics
from array import array
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from reelskit.delivery.cover_suggestions import save_sheet
from reelskit.delivery.runner import run_ffmpeg
from reelskit.film.soundtrack import has_sound
from reelskit.standards import (
    HOOK_CHANGE_LEVEL,
    HOOK_FLAT_SPREAD,
    HOOK_MOVE_LEVEL,
    HOOK_PICTURE_STEP_S,
    HOOK_S,
    HOOK_START_S,
    QUIET_SCENE_DB,
)
from reelskit.work_folder import work_folder

MEASURE_FPS = 10
MEASURE_SIZE = (90, 160)
SOUND_RATE = 8000
SOUND_STEP = SOUND_RATE // 50


@dataclass(frozen=True, slots=True)
class Start:
    """What the first seconds show and sound like. ``changes`` and ``first_sound_s`` are times in the film."""

    changes: tuple[float, ...]
    moving_share: float
    still_start: bool
    flat_start: bool
    has_sound: bool
    first_sound_s: float | None


def _difference(first: bytes, second: bytes) -> float:
    return sum(abs(one - two) for one, two in zip(first, second, strict=True)) / len(first)


def picture_measures(frames: Sequence[bytes], fps: int = MEASURE_FPS) -> tuple[tuple[float, ...], float, bool, bool]:
    """Return the times of picture changes, the share of moving steps, and whether the start stands still or is flat.

    A change that lasts several frames, such as a quick wipe, counts once.
    """
    steps = [_difference(first, second) for first, second in itertools.pairwise(frames)]
    changes, previous = [], False
    for index, step in enumerate(steps, start=1):
        large = step >= HOOK_CHANGE_LEVEL
        if large and not previous:
            changes.append(round(index / fps, 2))
        previous = large
    moving = [step >= HOOK_MOVE_LEVEL for step in steps]
    start = round(HOOK_START_S * fps)
    flat = all(statistics.pstdev(frame) <= HOOK_FLAT_SPREAD for frame in frames[:start])
    share = sum(moving) / len(moving) if moving else 0.0
    return tuple(changes), share, not any(moving[:start]), flat


def first_sound(samples: bytes) -> float | None:
    """Return the time of the first part of 16 bit mono sound that is louder than a quiet room."""
    values = array("h", samples[: len(samples) // 2 * 2])
    limit = 32768 * 10 ** (QUIET_SCENE_DB / 20)
    for start in range(0, len(values), SOUND_STEP):
        window = values[start : start + SOUND_STEP]
        if math.sqrt(sum(value * value for value in window) / len(window)) > limit:
            return round(start / SOUND_RATE, 2)
    return None


def measure(film: Path) -> Start:
    width, height = MEASURE_SIZE
    source = ("-i", film, "-t", f"{HOOK_S:g}")
    gray = f"fps={MEASURE_FPS},scale={width}:{height},format=gray"
    pixels = run_ffmpeg(*source, "-an", "-vf", gray, "-f", "rawvideo", "-")
    size = width * height
    frames = [pixels[start : start + size] for start in range(0, len(pixels), size)]
    if not frames:
        raise ValueError(f"cannot read any picture from {film.name}")
    sound = has_sound(film)
    heard = None
    if sound:
        heard = first_sound(run_ffmpeg(*source, "-vn", "-ac", "1", "-ar", str(SOUND_RATE), "-f", "s16le", "-"))
    return Start(*picture_measures(frames), has_sound=sound, first_sound_s=heard)


def save_strip(film: Path, out: Path) -> Path:
    """Save one picture with a frame of the film every quarter of a second, with its time."""
    count = round(HOOK_S / HOOK_PICTURE_STEP_S)
    with work_folder("reels-hook-") as folder:
        pattern = folder / "%02d.png"
        rate = f"fps={1 / HOOK_PICTURE_STEP_S:g}:round=up"
        run_ffmpeg("-i", film, "-vf", rate, "-frames:v", str(count), pattern)
        pictures = [file.read_bytes() for file in sorted(folder.glob("*.png"))]
    times = [index * HOOK_PICTURE_STEP_S for index in range(len(pictures))]
    return save_sheet(pictures, "png", times, out)
