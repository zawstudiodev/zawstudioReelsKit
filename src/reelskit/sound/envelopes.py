"""Turns a sound into calm curves from 0 to 1 that a picture can follow."""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from itertools import accumulate
from pathlib import Path

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from numpy.typing import NDArray

from reelskit.sound.beats import BASS_HZ, HOP, RATE, WINDOW, read_mono
from reelskit.sound.levels import QUIET_DB, STEPS_PER_S, amplitude, find_hits

LOWEST_HZ = 20.0
HIGH_HZ = 4000.0
RANGES = {
    "level": (LOWEST_HZ, RATE / 2),
    "bass": (LOWEST_HZ, BASS_HZ),
    "middle": (BASS_HZ, HIGH_HZ),
    "high": (HIGH_HZ, RATE / 2),
}
FAINTEST_RANGE_DB = -40.0
FALL_S = 0.15
ROUNDING = 3
DIGITS = 3

type Curve = NDArray[np.float64]
type Envelopes = dict[str, list[float]]


def silence() -> Envelopes:
    return {name: [0.0] for name in (*RANGES, "hit")}


def _falling(values: Iterable[float]) -> list[float]:
    """Let a value rise at once and fall slowly, because a small element would shake if it also fell at once."""
    kept = math.exp(-1 / (FALL_S * STEPS_PER_S))
    return list(accumulate(values, lambda last, value: max(value, last * kept)))


def _rounded(values: Sequence[float]) -> Curve:
    """Average each step with ``ROUNDING`` neighbors on both sides, the near ones most."""
    kernel = np.hanning(2 * ROUNDING + 3)[1:-1]
    result: Curve = np.convolve(np.pad(np.asarray(values), ROUNDING, mode="edge"), kernel / kernel.sum(), "valid")
    return result


def _amplitudes(samples: Curve) -> dict[str, Curve]:
    """Return the average level of every range around each step."""
    window = np.hanning(WINDOW).astype(np.float32)
    padded = np.pad(samples.astype(np.float32), (WINDOW // 2, WINDOW // 2 - 1))
    power = np.abs(np.fft.rfft(sliding_window_view(padded, WINDOW)[::HOP] * window, axis=1)) ** 2
    hertz = np.fft.rfftfreq(WINDOW, 1 / RATE)
    scale = 2 / (window @ window) / WINDOW
    return {
        name: np.sqrt(power[:, (hertz >= low) & (hertz < high)].sum(axis=1) * scale)
        for name, (low, high) in RANGES.items()
    }


def _hits(samples: Curve) -> list[float]:
    """Return 1 at the strongest hit of the sound and less at the others. Each one fades out like a range."""
    averages = np.sqrt((samples.reshape(-1, HOP) ** 2).mean(axis=1))
    hits = find_hits((20 * np.log10(np.maximum(averages, amplitude(QUIET_DB)))).tolist())
    strongest = max((hit.strength for hit in hits), default=1.0)
    values = [0.0] * len(averages)
    for hit in hits:
        values[round(hit.time * STEPS_PER_S)] = hit.strength / strongest
    return _falling(values)


def find_envelopes(samples: Curve) -> Envelopes:
    """Return the curves of mono sound with ``RATE`` samples per second, one value for each ``HOP``.

    In each curve 1 is the loudest moment of the sound. A range that is almost empty next to the whole sound stays
    low, because its noise would look like music.
    """
    curves = {name: _rounded(_falling(values.tolist())) for name, values in _amplitudes(samples).items()}
    loudest = float(curves["level"].max())
    if loudest < amplitude(QUIET_DB):
        return silence()
    faintest = loudest * amplitude(FAINTEST_RANGE_DB)
    found = {name: (curve / max(float(curve.max()), faintest)).tolist() for name, curve in curves.items()}
    return {
        name: [round(value, DIGITS) for value in values] for name, values in (found | {"hit": _hits(samples)}).items()
    }


def measure(file: Path, duration: float) -> Envelopes:
    """Measure a sound up to the end of the film. What is missing there counts as silence."""
    size = (round(duration * STEPS_PER_S) + 1) * HOP
    samples = read_mono(file, 0, duration)[:size]
    return find_envelopes(np.pad(samples, (0, size - len(samples))))
