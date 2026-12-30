"""What is left of a sound on a phone: one small speaker plays both channels and no low frequencies."""

from __future__ import annotations

from array import array
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from math import log10, sumprod
from pathlib import Path

from reelskit.delivery.runner import run_ffmpeg
from reelskit.delivery.video_input import sound_input
from reelskit.standards import (
    MAX_MONO_LOSS_DB,
    MAX_PHONE_SPEAKER_LOSS_DB,
    PHONE_QUIET_DB,
    PHONE_SPEAKER_CUT_HZ,
    PHONE_WINDOW_S,
)

RATE = 16_000
CHANNELS = 4
FLOOR = 1e-12
LOW, CANCELLED = "low", "cancelled"


@dataclass(frozen=True, slots=True)
class Loss:
    """A part of a sound that a phone loses. ``kind`` is ``low`` or ``cancelled``, ``decibels`` is the worst loss."""

    kind: str
    start: float
    end: float
    decibels: float


def _level(power: float) -> float:
    return 10 * log10(max(power, FLOOR))


def _window_losses(samples: Sequence[float]) -> Iterator[tuple[str, float]]:
    """Take interleaved left, right and the same two channels without low tones."""
    left, right, high_left, high_right = (samples[channel::CHANNELS] for channel in range(CHANNELS))
    count = len(left)
    stereo = (sumprod(left, left) + sumprod(right, right)) / (2 * count)
    if _level(stereo) < PHONE_QUIET_DB:
        return
    both = sumprod(left, right)
    mono = (sumprod(left, left) + sumprod(right, right) + 2 * both) / (4 * count)
    if (cancelled := _level(stereo) - _level(mono)) > MAX_MONO_LOSS_DB:
        yield CANCELLED, cancelled
        return
    high = (sumprod(high_left, high_left) + sumprod(high_right, high_right) + 2 * sumprod(high_left, high_right)) / (
        4 * count
    )
    if (low := _level(mono) - _level(high)) > MAX_PHONE_SPEAKER_LOSS_DB:
        yield LOW, low


def find_losses(samples: Sequence[float]) -> list[Loss]:
    """Return the lost parts, joined when windows of one kind follow each other."""
    size = round(PHONE_WINDOW_S * RATE) * CHANNELS
    found: list[Loss] = []
    for first in range(0, len(samples), size):
        window = samples[first : first + size]
        window = window[: len(window) // CHANNELS * CHANNELS]
        if not window:
            continue
        start = first / CHANNELS / RATE
        end = start + len(window) / CHANNELS / RATE
        for kind, decibels in _window_losses(window):
            if found and found[-1].kind == kind and found[-1].end == start:
                found[-1] = Loss(kind, found[-1].start, end, max(found[-1].decibels, decibels))
            else:
                found.append(Loss(kind, start, end, decibels))
    return found


def measure(file: Path) -> list[Loss]:
    """Read the first sound stream of a file with ffmpeg."""
    if not file.is_file():
        raise FileNotFoundError(f"no such file: {file}")
    cut = f"highpass=f={PHONE_SPEAKER_CUT_HZ}"
    graph = (
        f"[0:a:0]aresample={RATE},aformat=sample_fmts=flt:channel_layouts=stereo,asplit[full][other];"
        f"[other]{cut},{cut}[high];[full][high]amerge=inputs=2[out]"
    )
    output = run_ffmpeg(*sound_input(file), "-filter_complex", graph, "-map", "[out]", "-f", "f32le", "-")
    samples = array("f")
    samples.frombytes(output[: len(output) // 4 * 4])
    return find_losses(samples)
