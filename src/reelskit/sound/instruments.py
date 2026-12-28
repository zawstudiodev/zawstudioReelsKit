"""Instruments for ``score.py``: notes by MIDI number, drum variants and a sampler of a WAV file."""

from __future__ import annotations

import warnings
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path

import numpy as np
from scipy import signal
from scipy.io import wavfile

from reelskit.sound import synth
from reelskit.sound.synth import SR, Audio

PEAK = 0.8
_PARTIALS = 8
_STIFFNESS = 0.0004


def _at_peak(x: Audio, peak: float = PEAK) -> Audio:
    highest = float(np.abs(x).max(initial=0))
    result: Audio = x * (peak / highest) if highest else x
    return result


def _faded(x: Audio, seconds: float = 0.008) -> Audio:
    size = min(len(x), int(seconds * SR))
    out = x.copy()
    if size:
        ramp = np.linspace(1, 0, size)
        out[-size:] *= ramp if x.ndim == 1 else ramp[:, None]
    return out


def fm_bell(note: float, duration: float = 2.0, tau: float = 0.6) -> Audio:
    """Metallic bell: a sine whose phase is moved by two others that die out sooner."""
    t = synth.timebase(duration)
    f = synth.midi(note)
    strike = 3.0 * np.exp(-t / (tau * 0.4)) * np.sin(2 * np.pi * f * 1.4 * t)
    shimmer = 1.2 * np.exp(-t / (tau * 0.15)) * np.sin(2 * np.pi * f * 5.07 * t)
    return _at_peak(np.sin(2 * np.pi * f * t + strike + shimmer) * synth.decay(duration, tau, 0.001))


def piano(note: float, duration: float = 1.5) -> Audio:
    """Soft piano: slightly stretched overtones, of which the higher ones fade sooner."""
    t = synth.timebase(duration)
    f = synth.midi(note)
    out = np.zeros_like(t)
    for n in range(1, _PARTIALS + 1):
        pitch = f * n * np.sqrt(1 + _STIFFNESS * n**2)
        if pitch < SR * 0.45:
            out += np.sin(2 * np.pi * pitch * t) * np.exp(-t * (0.6 + 0.9 * n)) / n**1.6
    envelope = np.clip(t / 0.006, 0, 1) * np.clip((duration - t) / 0.08, 0, 1)
    return _at_peak(out * envelope)


def string(note: float, duration: float = 1.5, rng: np.random.Generator | None = None) -> Audio:
    """Plucked string by the Karplus-Strong method: a burst of noise runs through a delay as long as one wave."""
    rng = rng or np.random.default_rng(1)
    f = synth.midi(note)
    period = max(2, int(SR / f - 0.5))
    made = SR / (period + 0.5)
    count = int(duration * SR)
    needed = int(count * f / made) + 2
    excitation = np.zeros(needed)
    burst = rng.uniform(-1, 1, period)
    excitation[: min(period, needed)] = (burst - burst.mean())[:needed]
    feedback = np.zeros(period + 2)
    feedback[0] = 1
    feedback[period : period + 2] = -0.996 / 2
    ringing = signal.lfilter([1.0], feedback, excitation)
    tuned = np.interp(np.arange(count) * (f / made), np.arange(needed), ringing)
    return _at_peak(_faded(tuned, 0.03))


def warm_bass(note: float, duration: float = 0.5) -> Audio:
    """Round bass: a sine with a muted saw above it."""
    t = synth.timebase(duration)
    f = synth.midi(note)
    body = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(4 * np.pi * f * t)
    edge = synth.filtered(synth.saw(f, duration), "lowpass", min(f * 5, 900.0))
    return _at_peak(np.tanh(1.2 * (body + 0.4 * edge)) * synth.gate(duration, 0.012, 0.08))


def choir(note: float, duration: float = 2.0, rng: np.random.Generator | None = None) -> Audio:
    """Soft stereo pad of several voices that sing an "a". Add the notes of a chord yourself."""
    rng = rng or np.random.default_rng(1)
    t = synth.timebase(duration)
    out = np.zeros((len(t), 2))
    for index, detune in enumerate((-0.14, -0.06, 0.0, 0.07, 0.15)):
        vibrato = 0.12 * np.sin(2 * np.pi * rng.uniform(4.5, 6) * t + rng.uniform(0, 6.3))
        freq = 440.0 * 2 ** ((note + detune + vibrato - 69) / 12)
        voice = synth.saw(freq, duration, float(rng.random()))
        sung = sum(
            synth.filtered(voice, "bandpass", (center * 0.9, center * 1.12), 1) * gain
            for center, gain in ((700, 1.0), (1150, 0.6), (2700, 0.2))
        )
        out += synth.stereo(np.asarray(sung), (index - 2) * 0.4)
    slow = min(0.35, duration / 3)
    return _at_peak(out * synth.gate(duration, slow, slow)[:, None], 0.6)


def _kick(rng: np.random.Generator) -> Audio:
    return synth.kick(rng.uniform(0.34, 0.5), rng.uniform(0.6, 1.4))


def _snare(rng: np.random.Generator) -> Audio:
    duration, tone = 0.28, rng.uniform(170, 220)
    t = synth.timebase(duration)
    wires = synth.filtered(synth.noise(duration, rng), "bandpass", (1400, rng.uniform(7000, 11000)))
    skin = np.sin(2 * np.pi * tone * t) * np.exp(-t / 0.05)
    result: Audio = (wires * 0.6 + skin * 0.8) * synth.decay(duration, rng.uniform(0.06, 0.1), 0.001)
    return result


def _closed_hat(rng: np.random.Generator) -> Audio:
    return synth.hat(rng, rng.uniform(0.03, 0.06), rng.uniform(7500, 9500))


def _open_hat(rng: np.random.Generator) -> Audio:
    return synth.hat(rng, rng.uniform(0.16, 0.24), rng.uniform(6500, 8500))


def _tom(rng: np.random.Generator) -> Audio:
    duration, low = 0.4, rng.uniform(85, 160)
    t = synth.timebase(duration)
    freq = low * (1 + 0.6 * np.exp(-t / 0.04))
    return np.sin(2 * np.pi * np.cumsum(freq) / SR) * synth.decay(duration, 0.13, 0.001)


DRUMS: dict[str, Callable[[np.random.Generator], Audio]] = {
    "kick": _kick,
    "snare": _snare,
    "hat": _closed_hat,
    "open_hat": _open_hat,
    "tom": _tom,
}


def drum(name: str, variant: int = 1) -> Audio:
    """Return one drum of the set. The same name and variant give the same sound."""
    if name not in DRUMS:
        raise ValueError(f"no drum has the name '{name}', the set has: {', '.join(DRUMS)}")
    seed = [list(DRUMS).index(name), variant]
    return _at_peak(_faded(DRUMS[name](np.random.default_rng(seed))))


def _read_wav(path: Path) -> tuple[int, Audio]:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", wavfile.WavFileWarning)
            rate, samples = wavfile.read(path)
    except ValueError as error:
        raise ValueError(f"cannot read {path.name} as a WAV file: {error}") from None
    if not len(samples) or rate <= 0:
        raise ValueError(f"the WAV file has no sound: {path.name}")
    values = samples.astype(np.float64)
    if samples.dtype.kind == "u":
        values = (values - 128) / 128
    elif samples.dtype.kind == "i":
        values /= -float(np.iinfo(samples.dtype).min)
    if not np.isfinite(values).all():
        raise ValueError(f"the WAV file holds values that are not numbers: {path.name}")
    if values.ndim == 2 and values.shape[1] == 1:
        values = values[:, 0]
    return rate, values[:, :2] if values.ndim == 2 else values


def sampler(path: Path, note: float, base: float = 60, duration: float | None = None) -> Audio:
    """Play a WAV file at the pitch of ``note``, when the recording has the pitch of ``base``.

    As on a tape, a higher note is also shorter. ``duration`` cuts the sound and fades its end.
    """
    rate, samples = _read_wav(path)
    step = Fraction(SR / (rate * 2 ** ((note - base) / 12))).limit_denominator(1000)
    if not step:
        raise ValueError(f"the note {note:g} is too far above the base {base:g}")
    played: Audio = signal.resample_poly(samples, step.numerator, step.denominator, axis=0)
    if duration is not None:
        played = _faded(played[: max(0, int(duration * SR))])
    return played
