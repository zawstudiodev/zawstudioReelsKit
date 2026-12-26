"""Measures the colors of two clips and finds the correction that brings one close to the other.

On a logarithmic scale a correction is a line: contrast is its slope, and light with the gains of the colors is its
shift. So the spread and the mean of the values in both clips give the correction, an idea of Reinhard and others in
"Color Transfer between Images" (2001). It fits clips that show something alike, and a person has to look at the result.
"""

from __future__ import annotations

import shutil
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import batched
from math import exp, log, log2, sqrt
from pathlib import Path
from statistics import fmean, pvariance

from reelskit.delivery.runner import run_ffmpeg
from reelskit.delivery.video_input import video_input
from reelskit.film.clip_look import MIDDLE, Correction, Look
from reelskit.film.clips import read_source, still_filters
from reelskit.standards import DISPLAY_GAMMA, MATCH_MAX_COLOR_GAIN, MATCH_MAX_CONTRAST, MATCH_MAX_STOPS

MOMENTS = 9
BOX = 480
GAP = 8
GRID = 64
DARKEST, BRIGHTEST = 8, 250


@dataclass(frozen=True, slots=True)
class Colors:
    """Means of red, green and blue and their common spread, as logarithms of values where full light is 0."""

    means: tuple[float, ...]
    spread: float


@dataclass(frozen=True, slots=True)
class Match:
    """``limited`` names the values that would have to be stronger to reach the colors of the other clip."""

    correction: Correction
    limited: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Pictures:
    """Small pictures of a clip at even distances. ``look`` is what the clip gets in the film."""

    folder: Path
    look: Look

    @property
    def pattern(self) -> str:
        return f"{self.folder.name}/%d.png"

    @property
    def lut_name(self) -> str:
        return f"{self.folder.name}.cube"


def take_pictures(clip: Path, folder: Path) -> None:
    """Save pictures from the whole clip in BT.709 colors, before its look.

    A short clip or a recording of a screen can end with one long picture. The moments in it show the picture before.
    """
    source = read_source(clip)
    folder.mkdir()
    for number in range(MOMENTS):
        second, picture = source.duration * (number + 0.5) / MOMENTS, folder / f"{number}.png"
        opening = ["-ss", f"{second:.3f}", *video_input(clip), "-map", "0:V:0", "-frames:v", "1"]
        run_ffmpeg(*opening, "-vf", still_filters(source, (BOX, BOX)), "-update", "1", picture)
        if picture.is_file():
            continue
        if not number:
            raise ValueError(f"{clip.name} has no picture at {second:.2f} s, it is damaged or too short")
        shutil.copyfile(folder / f"{number - 1}.png", picture)


def measure(pictures: Pictures, name: str) -> Colors:
    """Measure the colors of the clip with this name. Pixels without detail, almost black or white, do not count."""
    filters = [*pictures.look.steps(pictures.lut_name), f"scale={GRID}:{GRID}:flags=area", "format=rgb24"]
    raw = ["-f", "rawvideo", "-"]
    data = run_ffmpeg("-i", pictures.pattern, "-vf", ",".join(filters), *raw, folder=pictures.folder.parent)
    kept = [pixel for pixel in batched(data, 3, strict=True) if min(pixel) >= DARKEST and max(pixel) <= BRIGHTEST]
    if not kept:
        raise ValueError(f"{name} is too dark or too bright to measure its colors")
    logs = [log(value / 255) if value else 0 for value in range(256)]
    colors = [[logs[value] for value in color] for color in zip(*kept, strict=True)]
    return Colors(tuple(map(fmean, colors)), sqrt(fmean(map(pvariance, colors))))


def match(file: str, clip: Colors, target: Colors) -> Match:
    """Return the correction that gives ``clip`` the mean and the spread of ``target``, within careful limits."""
    limited: list[str] = []

    def within(name: str, value: float, limit: float) -> float:
        if not 1 / limit <= value <= limit:
            limited.append(name)
        return min(max(value, 1 / limit), limit)

    has_detail = clip.spread and target.spread
    contrast = within("contrast", target.spread / clip.spread if has_detail else 1, MATCH_MAX_CONTRAST)
    pairs = zip(clip.means, target.means, strict=True)
    shifts = [(new - log(MIDDLE)) / contrast - (old - log(MIDDLE)) for old, new in pairs]
    red, light, blue = (exp(shift * DISPLAY_GAMMA) for shift in shifts)
    exposure = log2(within("exposure", light, 2**MATCH_MAX_STOPS))
    gains = (within(name, gain / light, MATCH_MAX_COLOR_GAIN) for name, gain in (("red", red), ("blue", blue)))
    return Match(Correction(file, *(round(value, 2) for value in (exposure, contrast, *gains))), tuple(limited))


def save_sheet(columns: Sequence[Pictures], out: Path) -> None:
    """Put three moments of every clip under each other and the clips side by side."""
    folder = columns[0].folder.parent
    parts: list[str] = []
    for number, column in enumerate(columns):
        column.look.save(folder / column.lut_name)
        steps = [*column.look.steps(column.lut_name), r"select=eq(mod(n\,3)\,1)"]
        parts.append(f"[{number}]{','.join(steps)},pad=iw+{GAP}:{BOX + GAP}:-1:-1,format=rgb24[c{number}]")
    names = "".join(f"[c{number}]" for number, _ in enumerate(columns))
    graph = ";".join([*parts, f"{names}hstack=inputs={len(columns)},tile=1x{MOMENTS // 3}"])
    inputs = [argument for column in columns for argument in ("-i", column.pattern)]
    run_ffmpeg(*inputs, "-filter_complex", graph, "-frames:v", "1", "-update", "1", out, folder=folder)
