"""How much two places of a track differ in the notes that sound around them."""

from __future__ import annotations

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from reelskit.sound.beats import RATE, Curve

STEP_S = 0.05
WINDOW = 8192
FRAMES_AT_ONCE = 512
LOWEST_NOTE_HZ = 55.0
NOTES = 84
RANGE_DB = 60.0
UNKNOWN_DB = 6.0


def _edges() -> list[int]:
    hertz = LOWEST_NOTE_HZ * 2 ** ((np.arange(NOTES + 1) - 0.5) / 12)
    return [int(edge) for edge in np.rint(hertz * WINDOW / RATE)]


def notes(samples: Curve) -> Curve:
    """Return the level of every note at every step, in dB above the quietest level that counts."""
    padded = np.pad(np.asarray(samples, dtype=np.float32), WINDOW // 2)
    frames = sliding_window_view(padded, WINDOW)[:: round(STEP_S * RATE)]
    shape, edges = np.hanning(WINDOW).astype(np.float32), _edges()
    power = np.concatenate(
        [
            np.add.reduceat(np.abs(np.fft.rfft(frames[first : first + FRAMES_AT_ONCE] * shape)) ** 2, edges, axis=1)
            for first in range(0, len(frames), FRAMES_AT_ONCE)
        ]
    )[:, :-1]
    levels = 10 * np.log10(np.maximum(power / max(power.max(), 1e-12), 1e-12))
    result: Curve = np.maximum(levels + RANGE_DB, 0)
    return result


def differences(levels: Curve, lag: int, reach: int) -> Curve:
    """Compare every step with the one ``lag`` steps earlier, over ``reach`` steps on both sides of it.

    The result is an average in dB in which loud notes count more. Nothing is known about the time before the start and
    after the end of the track, so it counts as ``UNKNOWN_DB``.
    """
    late, early = levels[lag:], levels[: len(levels) - lag]
    louder = np.maximum(late, early)
    known = np.full(len(levels) + 2 * reach, UNKNOWN_DB)
    apart = (np.abs(late - early) * louder).sum(axis=1) / np.maximum(louder.sum(axis=1), 1e-9)
    known[reach + lag : reach + len(levels)] = apart
    result: Curve = np.convolve(known, np.full(2 * reach, 1 / (2 * reach)), "valid")
    return result


def between(levels: Curve, first: Curve, second: Curve, reach_s: float) -> Curve:
    """Return the difference of each pair of places, given in seconds."""
    late = np.rint(np.maximum(first, second) / STEP_S).astype(int)
    lags = np.rint(np.abs(first - second) / STEP_S).astype(int)
    result, reach = np.full(len(late), UNKNOWN_DB), max(round(reach_s / STEP_S), 1)
    for lag in np.unique(lags):
        chosen = lags == lag
        result[chosen] = differences(levels, int(lag), reach)[np.minimum(late[chosen], len(levels))]
    return result
