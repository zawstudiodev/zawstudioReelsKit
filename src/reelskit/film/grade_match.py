"""Simple corrections that bring the colors of one clip near to the colors of another one."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from math import sqrt
from pathlib import Path

from reelskit.delivery.video_input import video_input
from reelskit.film.clips import read_source, video_colors
from reelskit.film.look import Grade
from reelskit.standards import GRADE_CLIPPED_SHARE, GRADE_CONTRAST, GRADE_GAIN, MATCH_FRAMES, MATCH_WIDTH

LUMA = (0.2126, 0.7152, 0.0722)


@dataclass(frozen=True, slots=True)
class Colors:
    """Mean of each channel, mean and spread of the brightness, and the value that only few pixels exceed."""

    means: tuple[float, float, float]
    luma: float
    spread: float
    high: float


def measure(pixels: bytes) -> Colors:
    """Measure raw RGB pictures."""
    count = len(pixels) // 3
    if not count:
        raise ValueError("there is no picture to measure")
    channels = [pixels[index::3] for index in range(3)]
    means = tuple(sum(channel) / count for channel in channels)
    lumas = [sum(w * v for w, v in zip(LUMA, pixel, strict=True)) for pixel in zip(*channels, strict=True)]
    luma = sum(lumas) / count
    spread = sqrt(sum((value - luma) ** 2 for value in lumas) / count)
    brightest = sorted(map(max, *channels))
    high = brightest[min(int(count * (1 - GRADE_CLIPPED_SHARE)), count - 1)]
    return Colors((means[0], means[1], means[2]), luma, spread, high)


def _bounded(value: float, limits: tuple[float, float]) -> float:
    return min(max(value, limits[0]), limits[1])


def matching(source: Colors, target: Colors) -> Grade:
    """Return the grade for ``source``. It is held back where it would push bright pixels, such as skin, to white."""
    exposure = _bounded(target.luma / max(source.luma, 1), GRADE_GAIN)
    ratios = [aim / max(mean, 1) for mean, aim in zip(source.means, target.means, strict=True)]
    red, blue = (_bounded(ratios[index] / max(ratios[1], 0.01), GRADE_GAIN) for index in (0, 2))
    strongest = max(red, blue, 1)
    if source.high < 255 and source.high * exposure * strongest > 255:
        exposure = _bounded(255 / (max(source.high, 1) * strongest), GRADE_GAIN)
    contrast = _bounded(target.spread / max(source.spread * exposure, 1), GRADE_CONTRAST)
    pivot = _bounded(source.luma * exposure, (0, 255))
    if contrast > 1 and source.high < 255:
        top = source.high * exposure * strongest
        if top > pivot:
            contrast = max(min(contrast, (255 - pivot) / (top - pivot)), 1)
    return Grade(round(exposure, 3), round(contrast, 3), round(red, 3), round(blue, 3), round(pivot, 1))


def sample(file: Path) -> Colors:
    """Measure pictures spread over the whole clip."""
    source = read_source(file)
    rate = MATCH_FRAMES / max(source.duration, 0.1)
    filters = [f"fps={rate:.6f}", *video_colors(source), f"scale={MATCH_WIDTH}:-2", "format=rgb24"]
    command = ["ffmpeg", "-v", "error", *video_input(file), "-map", "0:V:0", "-vf", ",".join(filters)]
    command += ["-frames:v", str(MATCH_FRAMES), "-f", "rawvideo", "-"]
    result = subprocess.run(command, capture_output=True, check=False)
    if result.returncode != 0:
        raise ValueError(f"cannot read the pictures of {file.name}")
    return measure(result.stdout)


def comparison(source: Path, target: Path, grade: Grade, out: Path) -> None:
    """Save one picture: the source before, the source after the grade and the clip that it should look like."""
    command = ["ffmpeg", "-y", "-v", "error"]
    for file in (source, target):
        command += ["-ss", f"{read_source(file).duration / 2:.3f}", *video_input(file)]
    size = "scale=-2:720,format=gbrp"
    after = ",".join(grade.filters() or ["null"])
    graph = (
        f"[0:V:0]{','.join([*video_colors(read_source(source)), size])},split[before][copy];[copy]{after}[after];"
        f"[1:V:0]{','.join([*video_colors(read_source(target)), size])}[target];"
        "[before][after][target]hstack=inputs=3,format=rgb24[out]"
    )
    command += ["-filter_complex", graph, "-map", "[out]", "-frames:v", "1", "-update", "1", str(out)]
    result = subprocess.run(command, capture_output=True, text=True, errors="replace", check=False)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {result.stderr[-400:]}")
