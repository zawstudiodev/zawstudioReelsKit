"""Cleans a voice recording with the filters of FFmpeg and measures the noise in its pauses."""

from __future__ import annotations

import math
import re
from array import array
from pathlib import Path
from typing import NamedTuple

from reelskit.delivery.output import replacing
from reelskit.delivery.runner import run_ffmpeg
from reelskit.delivery.video_input import sound_input
from reelskit.standards import (
    VOICE_CLEAN_FLOOR_DB,
    VOICE_DEESS,
    VOICE_FLOOR_OFFSET_DB,
    VOICE_LOW_CUT_HZ,
    VOICE_MAX_GAIN_DB,
    VOICE_RATIO,
    VOICE_REDUCTION_DB,
    VOICE_THRESHOLD_DB,
)

PICTURE_TYPES = frozenset({".m4v", ".mkv", ".mov", ".mp4"})
_RATE = 16000
_WINDOW = _RATE // 20
_SILENCE_DB = -120.0
_MODEL_NAME = re.compile(r"[\w.-]+")


class Levels(NamedTuple):
    """Loudness in dB below full scale: of the pauses and of the voice."""

    noise: float
    voice: float


def levels(samples: array[int]) -> Levels:
    """Take the quiet tenth of short windows as the noise and the loud tenth as the voice."""
    found = []
    for start in range(0, len(samples) - _WINDOW + 1, _WINDOW):
        power = sum(value * value for value in samples[start : start + _WINDOW]) / _WINDOW
        found.append(10 * math.log10(power / 32768**2) if power else _SILENCE_DB)
    if not found:
        raise ValueError("the recording is too short to measure")
    found.sort()
    return Levels(found[len(found) // 10], found[len(found) * 9 // 10])


def measure(file: Path) -> Levels:
    arguments = (*sound_input(file), "-map", "0:a:0", "-ac", "1", "-ar", str(_RATE), "-f", "s16le", "-")
    content = run_ffmpeg(*arguments)
    return levels(array("h", content[: len(content) // 2 * 2]))


def filters(before: Levels, strength: str, model: str = "") -> list[str]:
    """Return the chain. A recording that is already clean gets no noise reduction, which would only harm the voice."""
    chain = [f"highpass=f={VOICE_LOW_CUT_HZ}"]
    if before.noise > VOICE_CLEAN_FLOOR_DB:
        floor = min(max(before.noise + VOICE_FLOOR_OFFSET_DB, -80.0), -20.0)
        chain.append(f"arnndn=m={model}" if model else f"afftdn=nr={VOICE_REDUCTION_DB[strength]}:nf={floor:.0f}")
    chain.append(f"deesser=i={VOICE_DEESS}")
    chain.append(f"acompressor=threshold={VOICE_THRESHOLD_DB}dB:ratio={VOICE_RATIO}:attack=10:release=200")
    return chain


def clean(source: Path, out: Path, strength: str, model: Path | None = None) -> tuple[Levels, Levels]:
    """Write a cleaned copy to ``out`` and return the levels before and after. The voice keeps its loudness."""
    if model and not _MODEL_NAME.fullmatch(model.name):
        raise ValueError(f"rename the model {model.name}, only letters, digits, dots and - can be in its name")
    before = measure(source)
    chain = filters(before, strength, model.name if model else "")
    folder = model.parent if model else None
    opened = sound_input(source.resolve())
    mono = ("-map", "0:a:0", "-af", ",".join(chain), "-ac", "1", "-ar", str(_RATE), "-f", "s16le", "-")
    content = run_ffmpeg(*opened, *mono, folder=folder)
    processed = levels(array("h", content[: len(content) // 2 * 2]))
    gain = min(max(before.voice - processed.voice, -VOICE_MAX_GAIN_DB), VOICE_MAX_GAIN_DB)
    chain += [f"volume={gain:.2f}dB", "alimiter=limit=0.89:level=false:latency=1", "aresample=48000"]
    with replacing(out) as target:
        arguments = [*opened, "-map", "0:a:0", "-af", ",".join(chain)]
        if out.suffix.lower() in PICTURE_TYPES:
            arguments += ["-map", "0:v?", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k"]
        else:
            arguments += ["-vn", "-c:a", "pcm_s16le"]
        run_ffmpeg(*arguments, target.resolve(), folder=folder)
    return before, measure(out)
