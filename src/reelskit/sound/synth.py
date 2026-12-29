from __future__ import annotations

from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy import signal

SR = 48_000

type Audio = NDArray[np.float64]


def midi(note: float) -> float:
    """Convert a MIDI note number to a frequency in hertz."""
    return float(440.0 * 2 ** ((note - 69) / 12))


def timebase(duration: float) -> Audio:
    return np.arange(int(duration * SR), dtype=np.float64) / SR


def decay(duration: float, tau: float, attack: float = 0.002) -> Audio:
    """Exponential decay with a short linear attack and a click-free tail."""
    t = timebase(duration)
    envelope: Audio = np.exp(-t / tau) * np.clip(t / attack, 0, 1)
    fade = min(len(t), int(0.008 * SR))
    envelope[-fade:] *= np.linspace(1, 0, fade)
    return envelope


def gate(duration: float, attack: float, release: float) -> Audio:
    """Trapezoid envelope for sustained sounds."""
    t = timebase(duration)
    return np.clip(np.minimum(t / attack, (duration - t) / release), 0, 1)


def stereo(mono: Audio, pan: float = 0.0) -> Audio:
    """Place a mono signal in the stereo field with constant power. Pan runs from -1 to 1."""
    angle = (pan + 1) * np.pi / 4
    result: Audio = np.stack([mono * np.cos(angle), mono * np.sin(angle)], axis=1) * np.sqrt(2)
    return result


def noise(duration: float, rng: np.random.Generator, channels: int = 1) -> Audio:
    size = int(duration * SR)
    return rng.standard_normal(size) if channels == 1 else rng.standard_normal((size, channels))


def filtered(x: Audio, kind: str, cutoff: float | tuple[float, float], order: int = 2) -> Audio:
    if not x.size:
        return x.copy()
    sections: Any = signal.butter(order, cutoff, kind, fs=SR, output="sos")
    result: Audio = signal.sosfilt(sections, x, axis=0)
    return result


def sweep_filter(x: Audio, cutoff: Audio, q: float = 0.8, kind: str = "low", block: int = 64) -> Audio:
    """Resonant biquad whose cutoff follows an envelope, updated every ``block`` samples."""
    out = np.empty_like(x)
    state = np.zeros((2, *x.shape[1:]))
    for start in range(0, len(x), block):
        w = 2 * np.pi * float(np.clip(cutoff[min(start, len(cutoff) - 1)], 25, SR * 0.45)) / SR
        alpha, cosine = np.sin(w) / (2 * q), np.cos(w)
        if kind == "low":
            b = np.array([(1 - cosine) / 2, 1 - cosine, (1 - cosine) / 2])
        elif kind == "high":
            b = np.array([(1 + cosine) / 2, -(1 + cosine), (1 + cosine) / 2])
        else:
            b = np.array([alpha, 0.0, -alpha])
        a = np.array([1 + alpha, -2 * cosine, 1 - alpha])
        out[start : start + block], state = signal.lfilter(b, a, x[start : start + block], axis=0, zi=state)
    return out


def saw(freq: float | Audio, duration: float, phase: float = 0.0) -> Audio:
    """Band-limited sawtooth using PolyBLEP correction."""
    count = int(duration * SR)
    step = np.broadcast_to(np.asarray(freq, dtype=np.float64) / SR, (count,))
    p = (phase + np.cumsum(step)) % 1.0
    wave = 2 * p - 1
    low, high = p < step, p > 1 - step
    rising = p[low] / step[low]
    wave[low] -= 2 * rising - rising**2 - 1
    falling = (p[high] - 1) / step[high]
    wave[high] -= falling**2 + 2 * falling + 1
    return wave


def supersaw(
    notes: list[int], duration: float, rng: np.random.Generator, voices: int = 7, detune: float = 0.11
) -> Audio:
    """Wide stack of detuned saws for a chord. Detune is the outer spread in semitones."""
    out = np.zeros((int(duration * SR), 2))
    for note in notes:
        for index in range(voices):
            offset = (index / (voices - 1) * 2 - 1) if voices > 1 else 0.0
            voice = saw(midi(note + offset * detune), duration, float(rng.random()))
            out += stereo(voice, offset * (1 if index % 2 else -1) * 0.9)
    result: Audio = out / np.sqrt(len(notes) * voices)
    return result


def kick(duration: float = 0.42, punch: float = 1.0) -> Audio:
    t = timebase(duration)
    freq = 52 + 160 * np.exp(-t / 0.028) + 900 * np.exp(-t / 0.0035)
    body = np.sin(2 * np.pi * np.cumsum(freq) / SR) * decay(duration, 0.11, 0.0008)
    result: Audio = np.tanh(body * (1.8 + punch)) * 0.95
    return result


def clap(rng: np.random.Generator, duration: float = 0.3) -> Audio:
    """Layered clap: three early bursts, a noise tail and a short tonal body."""
    t = timebase(duration)
    raw = filtered(noise(duration, rng, 2), "bandpass", (900, 9000))
    envelope = sum(np.where(t >= o, np.exp(-np.maximum(t - o, 0) / 0.006), 0.0) for o in (0.0, 0.011, 0.022))
    envelope = envelope * 0.7 + np.where(t >= 0.026, np.exp(-np.maximum(t - 0.026, 0) / 0.075), 0.0)
    body = np.sin(2 * np.pi * 196 * t) * np.exp(-t / 0.045) * 0.5
    result: Audio = raw * envelope[:, None] * 0.75 + body[:, None]
    return result


def hat(rng: np.random.Generator, length: float = 0.05, bright: float = 8500) -> Audio:
    duration = length * 5
    return filtered(noise(duration, rng), "highpass", bright, 4) * decay(duration, length, 0.0006)


def fm_bass(note: float, duration: float, index: float = 4.0, tau: float = 0.16) -> Audio:
    """Growling FM bass with a clean sine sub underneath."""
    t = timebase(duration)
    f = midi(note)
    modulator = np.sin(2 * np.pi * f * t) + 0.5 * np.sin(2 * np.pi * f * 2.004 * t)
    amount = index * np.exp(-t / tau) + 0.5
    growl = np.tanh(1.6 * np.sin(2 * np.pi * f * 2 * t + amount * modulator))
    sub = np.sin(2 * np.pi * f * t)
    return (sub * 0.85 + filtered(growl, "highpass", 110) * 0.42) * gate(duration, 0.004, 0.03)


def pluck(note: float, duration: float = 0.45, tau: float = 0.13, bright: float = 6500) -> Audio:
    """Short filtered double-saw pluck."""
    raw = saw(midi(note + 0.06), duration) + saw(midi(note - 0.06), duration, 0.4)
    cutoff = midi(note) * 1.5 + bright * np.exp(-timebase(duration) / 0.055)
    return sweep_filter(raw, cutoff, 1.4) * decay(duration, tau) * 0.4


def vocal_chop(note: float, duration: float, vowel: str = "a") -> Audio:
    """Saw source pushed through vowel formants for a voice-like lead."""
    formants = {
        "a": ((780, 1.0), (1180, 0.7), (2700, 0.35), (3600, 0.2)),
        "o": ((480, 1.0), (860, 0.6), (2500, 0.18), (3400, 0.1)),
        "e": ((520, 1.0), (1850, 0.6), (2550, 0.4), (3600, 0.2)),
    }[vowel]
    t = timebase(duration)
    glide = note - 1.6 * np.exp(-t / 0.022) + 0.14 * np.sin(2 * np.pi * 5.6 * t) * np.clip(t / 0.2, 0, 1)
    freq = 440.0 * 2 ** ((glide - 69) / 12)
    source = saw(freq, duration) + 0.5 * saw(freq * 1.004, duration, 0.3)
    voiced = sum(filtered(source, "bandpass", (center * 0.91, center * 1.1), 1) * gain for center, gain in formants)
    result: Audio = np.asarray(voiced) * gate(duration, 0.008, min(0.09, duration / 2)) * 1.1
    return result


def bell(note: float, duration: float = 1.2, tau: float = 0.35) -> Audio:
    t = timebase(duration)
    f = midi(note)
    ring = np.sin(2 * np.pi * f * t + 2.2 * np.exp(-t / 0.12) * np.sin(2 * np.pi * f * 3.5 * t))
    result: Audio = ring * decay(duration, tau, 0.001) * 0.5
    return result


def boom(duration: float = 1.8, start: float = 95, end: float = 34) -> Audio:
    """Cinematic low hit with a falling pitch."""
    t = timebase(duration)
    freq = end + (start - end) * np.exp(-t / 0.12)
    return np.tanh(2.2 * np.sin(2 * np.pi * np.cumsum(freq) / SR) * decay(duration, duration * 0.3))


def crash(rng: np.random.Generator, duration: float = 2.2) -> Audio:
    return filtered(noise(duration, rng, 2), "highpass", 4200, 2) * decay(duration, duration * 0.24)[:, None] * 0.5


def whoosh(rng: np.random.Generator, duration: float = 0.7, peak: float = 0.72, top: float = 5200) -> Audio:
    """Band-swept noise that swells to ``peak`` (fraction of its length) while panning across."""
    t = timebase(duration) / duration
    shape = np.where(t < peak, (t / peak) ** 2.6, ((1 - t) / (1 - peak)) ** 2.0)
    swept = sweep_filter(noise(duration, rng, 2), 240 + top * shape, 1.1, "band")
    pan = np.clip(t * 1.4 - 0.2, 0, 1)
    result: Audio = swept * np.stack([np.cos(pan * np.pi / 2), np.sin(pan * np.pi / 2)], axis=1) * shape[:, None] * 1.6
    return result


def riser(rng: np.random.Generator, duration: float, low: float = 200, high: float = 11000) -> Audio:
    """Noise and saw build-up whose filter, pitch and level climb together."""
    t = timebase(duration) / duration
    air = sweep_filter(noise(duration, rng, 2), low * (high / low) ** t, 1.6, "band")
    freq = 110 * 2 ** (2 * t**1.6)
    tone = np.stack([saw(freq, duration), saw(freq * 1.008, duration, 0.5)], axis=1)
    tone = sweep_filter(tone, 300 + 6000 * t**2, 1.2)
    return (air * 0.9 + tone * 0.16) * (t**1.8)[:, None]


def click(pitch: float = 2400, tau: float = 0.006) -> Audio:
    t = timebase(0.06)
    return (np.sin(2 * np.pi * pitch * t) + 0.4 * np.sin(2 * np.pi * pitch * 2.7 * t)) * decay(0.06, tau, 0.0004)


def zap(start: float = 2800, end: float = 320, duration: float = 0.22) -> Audio:
    t = timebase(duration)
    freq = end + (start - end) * np.exp(-t / (duration * 0.22))
    return np.sin(2 * np.pi * np.cumsum(freq) / SR) * decay(duration, duration * 0.35)
