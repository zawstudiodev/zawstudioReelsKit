"""Treatments of a finished sound for ``score.py``. Each takes mono or stereo and returns a new sound."""

from __future__ import annotations

import numpy as np

from reelskit.sound import synth
from reelskit.sound.synth import SR, Audio


def filter_sweep(x: Audio, start: float, end: float, kind: str = "low", q: float = 1.2) -> Audio:
    """Move the cutoff of a resonant filter from ``start`` to ``end`` hertz over the whole sound."""
    if min(start, end) <= 0:
        raise ValueError("the cutoff of a filter sweep must be above 0 Hz")
    cutoff = start * (end / start) ** np.linspace(0, 1, len(x))
    return synth.sweep_filter(x, cutoff, q, kind)


def chorus(x: Audio, depth: float = 0.004, rate: float = 0.8, mix: float = 0.5) -> Audio:
    """Add two copies whose short delay slowly changes. A stereo sound gets a different delay on each side."""
    if not x.size:
        return x.copy()
    at = np.arange(len(x), dtype=np.float64)
    out = np.empty_like(x)
    channels = x.reshape(len(x), -1)
    for side in range(channels.shape[1]):
        copies = sum(
            np.interp(
                at - (0.015 + depth * np.sin(2 * np.pi * rate * at / SR + phase + side * np.pi / 2)) * SR,
                at,
                channels[:, side],
                left=0.0,
            )
            for phase in (0.0, np.pi)
        )
        out.reshape(len(x), -1)[:, side] = channels[:, side] * (1 - mix) + np.asarray(copies) / 2 * mix
    return out


def distortion(x: Audio, drive: float = 2.0) -> Audio:
    """Round off the peaks softly. A higher ``drive`` sounds rougher, and the highest point stays as high."""
    if drive <= 0:
        raise ValueError("drive must be above 0")
    peak = float(np.abs(x).max(initial=0))
    if not peak:
        return x.copy()
    result: Audio = np.tanh(x / peak * drive) / np.tanh(drive) * peak
    return result


def reverse(x: Audio) -> Audio:
    """Play the sound backwards, with a short fade at both ends so that it does not click."""
    out = x[::-1].copy()
    size = min(len(out) // 2, int(0.004 * SR))
    if size:
        ramp = np.linspace(0, 1, size) if x.ndim == 1 else np.linspace(0, 1, size)[:, None]
        out[:size] *= ramp
        out[-size:] *= ramp[::-1]
    return out


def stutter(x: Audio, piece: float = 0.08, repeats: int = 4, at: float = 0.0) -> Audio:
    """Repeat the ``piece`` seconds that start at ``at``, and then go on with the sound after them."""
    start, size = int(at * SR), int(piece * SR)
    if size <= 0 or repeats < 1 or not 0 <= start < len(x):
        raise ValueError("stutter needs a piece inside the sound and at least one repeat")
    part = x[start : start + size].copy()
    edge = min(len(part) // 2, int(0.002 * SR))
    if edge:
        ramp = np.linspace(0, 1, edge) if x.ndim == 1 else np.linspace(0, 1, edge)[:, None]
        part[:edge] *= ramp
        part[-edge:] *= ramp[::-1]
    result: Audio = np.concatenate([x[:start], *([part] * repeats), x[start + size :]])
    return result
