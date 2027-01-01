"""Finds the smallest file that keeps the picture, by encoding short samples and measuring them with XPSNR."""

from __future__ import annotations

import re
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass, replace
from functools import cache
from pathlib import Path

from reelskit.delivery.encoding import video_arguments
from reelskit.delivery.profiles import QUALITIES, Quality, Size
from reelskit.delivery.runner import require_ffmpeg, run_ffmpeg
from reelskit.delivery.timing import Span
from reelskit.standards import (
    AUTO_BUFFER_S,
    AUTO_CRFS,
    AUTO_MAX_SAMPLES,
    AUTO_SAMPLE_S,
    AUTO_SAMPLE_SHARE,
    XPSNR_CEILING_DB,
    XPSNR_TARGET_DB,
)

SOURCE = replace(QUALITIES["standard"], name="sample", crf=0, preset="ultrafast")
_STATS = "xpsnr.log"


@dataclass(frozen=True, slots=True)
class Sample:
    """Part of the film rendered without loss, and the second of the film where it starts."""

    file: Path
    start_s: float


@dataclass(frozen=True, slots=True)
class Measured:
    """``score_db`` is the mean of the weakest sample. ``worst_db`` is the weakest frame, at ``worst_s`` of the film."""

    crf: int
    score_db: float
    worst_db: float
    worst_s: float

    @property
    def reached(self) -> bool:
        return self.score_db >= XPSNR_TARGET_DB


@cache
def measurable() -> bool:
    require_ffmpeg()
    command = ["ffmpeg", "-hide_banner", "-filters"]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    return bool(re.search(r"^ \S+ +xpsnr ", result.stdout, re.MULTILINE))


def sample_spans(duration: float, fps: int) -> list[Span]:
    """Spread short samples over the film. Together they take a tenth of it, but at least one second."""
    frames, length = round(duration * fps), round(AUTO_SAMPLE_S * fps)
    count = min(AUTO_MAX_SAMPLES, max(1, round(duration * AUTO_SAMPLE_SHARE / AUTO_SAMPLE_S)))
    if frames <= length:
        return [Span(0, frames, fps)]
    starts = (min(frames - length, max(0, round(frames * (i + 0.5) / count - length / 2))) for i in range(count))
    return [Span(start, start + length, fps) for start in starts]


def frame_scores(stats: str) -> list[float]:
    """Read the luma XPSNR of every frame. A frame without any difference is infinite, so it gets the ceiling."""
    found = re.findall(r"^n: *\d+ +XPSNR +y: *(inf|[\d.]+)", stats, re.MULTILINE)
    return [min(float(value), XPSNR_CEILING_DB) for value in found]


def _measure(samples: Sequence[Sample], fps: int, size: Size, quality: Quality, folder: Path) -> Measured:
    """Encode with a small rate buffer. A full one lets a short sample use far more than the bitrate cap of the film."""
    scores, worst = [], (XPSNR_CEILING_DB, 0.0)
    for sample in samples:
        encoded = folder / "candidate.mp4"
        run_ffmpeg("-i", sample.file, "-an", *video_arguments(fps, size, quality, AUTO_BUFFER_S), encoded)
        compare = f"xpsnr=stats_file={_STATS}"
        run_ffmpeg("-i", encoded, "-i", sample.file, "-lavfi", compare, "-f", "null", "-", folder=folder)
        frames = frame_scores((folder / _STATS).read_text(encoding="utf-8", errors="replace"))
        if not frames:
            raise RuntimeError("ffmpeg measured no frame with xpsnr")
        scores.append(sum(frames) / len(frames))
        lowest = min(frames)
        if lowest < worst[0]:
            worst = lowest, sample.start_s + frames.index(lowest) / fps
    return Measured(quality.crf, min(scores), *worst)


def search(samples: Sequence[Sample], fps: int, size: Size, codec: str, folder: Path) -> Measured:
    """Return the highest CRF that reaches the target, or the lowest CRF when none does."""
    tried: dict[int, Measured] = {}

    def at(index: int) -> Measured:
        if index not in tried:
            quality = replace(QUALITIES["standard"], crf=AUTO_CRFS[index], codec=codec)
            tried[index] = _measure(samples, fps, size, quality, folder)
        return tried[index]

    low, high = 0, len(AUTO_CRFS) - 1
    while low < high:
        middle = (low + high + 1) // 2
        if at(middle).reached:
            low = middle
        else:
            high = middle - 1
    return at(low)
