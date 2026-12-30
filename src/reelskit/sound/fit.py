"""Makes a track last as long as the film: repeats bars of it, or joins its own ending to its start."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from itertools import accumulate
from pathlib import Path

import numpy as np

from reelskit.sound.beats import RATE, Curve, NoBeatError, find_beats, read_mono, strongest_beat
from reelskit.standards import (
    BEATS_PER_BAR,
    MIN_LOOP_BARS,
    MUSIC_END_BELOW_PEAK_DB,
    MUSIC_ENDING_S,
    MUSIC_JOIN_NO_BEAT_S,
    MUSIC_JOIN_S,
)

FRAME = 1024
BANDS = 24
SLICES = 8
LEVEL_STEP_S = 0.02
ALIKE_MARGIN = 0.15
SAME_S = 0.001

type Piece = tuple[float, float]
type Difference = Callable[[float, float], float]


@dataclass(frozen=True, slots=True)
class Plan:
    """The pieces of a track that play one after another, in seconds of the track, and the cross-fade between them."""

    pieces: tuple[Piece, ...]
    join_s: float
    duration: float
    has_beat: bool = True

    @property
    def joins(self) -> list[tuple[float, float, float]]:
        """Return for every join its second in the film and the seconds of the track that it leaves and enters."""
        times = accumulate(end - start for start, end in self.pieces)
        return [
            (at, before[1], after[0]) for at, before, after in zip(times, self.pieces, self.pieces[1:], strict=False)
        ]

    def graph(self, name: str) -> str:
        """Return the ffmpeg filters that play the pieces. ``name`` keeps the labels of two tracks apart."""
        last = len(self.pieces) - 1
        spans = []
        for number, (start, end) in enumerate(self.pieces):
            first = start - (self.join_s / 2 if number else 0)
            spans.append((max(first, 0), end + (self.join_s / 2 if number < last else self.join_s)))
        cuts = [f"atrim=start={start:.4f}:end={end:.4f},asetpts=PTS-STARTPTS" for start, end in spans]
        finish = f"atrim=duration={self.duration:g},asetpts=PTS-STARTPTS"
        if not last:
            return f"{cuts[0]},{finish}"
        chains = [f"asplit={last + 1}" + "".join(f"[{name}i{n}]" for n in range(last + 1))]
        chains += [f"[{name}i{n}]{cut}[{name}p{n}]" for n, cut in enumerate(cuts)]
        curve = "tri" if self.has_beat else "qsin"
        joined = f"[{name}p0]"
        for number in range(1, last + 1):
            fade = f"{joined}[{name}p{number}]acrossfade=d={self.join_s:g}:c1={curve}:c2={curve}"
            joined = f"[{name}j{number}]"
            chains.append(f"{fade}{joined}" if number < last else f"{fade},{finish}")
        return ";".join(chains)


def _loop(length: float, borders: Sequence[float], difference: Difference, join: float) -> Piece:
    """Choose the second that the repeat starts from and the one that it leaves, both on bar borders."""
    if len(borders) > MIN_LOOP_BARS:
        usable = [b for b in borders if join / 2 <= b <= length - join / 2]
        pairs = [(a, b) for n, a in enumerate(usable) for b in usable[n + MIN_LOOP_BARS :]]
        if pairs:
            scored = [(difference(a, b), a, b) for a, b in pairs]
            best = min(score for score, _, _ in scored)
            alike = [(a, b) for score, a, b in scored if score <= best + ALIKE_MARGIN]
            return max(alike, key=lambda pair: pair[1] - pair[0])
    return join / 2, length - join / 2


def _looped(loop: Piece, duration: float) -> list[Piece]:
    back, leave = loop
    pieces = [(0.0, min(leave, duration))]
    left = duration - leave
    while left > SAME_S:
        step = min(leave - back, left)
        pieces.append((back, back + step))
        left -= step
    return pieces


def _next_border(loop: Piece, borders: Sequence[float], wanted: float) -> float:
    """Return the first second of the looped track, at or after ``wanted``, that lies on a bar border."""
    back, leave = loop
    found = [b for b in borders if wanted - SAME_S <= b <= leave + SAME_S]
    again = [b - back for b in borders if back + SAME_S < b <= leave + SAME_S]
    if not found and again:
        turns = max(int((wanted - leave) // (leave - back)), 0)
        later = (leave + turn * (leave - back) + step for turn in (turns, turns + 1) for step in again)
        found = [next((second for second in later if second >= wanted - SAME_S), wanted)]
    return found[0] if found else wanted


def arrange(
    length: float, duration: float, mode: str, borders: Sequence[float], difference: Difference, last_note: float
) -> Plan:
    """Plan the pieces for ``duration`` seconds. ``borders`` are the bar borders, none without a clear beat."""
    has_beat = len(borders) > MIN_LOOP_BARS
    join = MUSIC_JOIN_S if has_beat else MUSIC_JOIN_NO_BEAT_S
    if length < 2 * join:
        raise ValueError(f"the track has only {length:.1f} s of sound, too little to fit it to the film")
    loop = _loop(length, borders, difference, join)
    if mode == "loop":
        pieces = [(0.0, duration)] if length >= duration else _looped(loop, duration)
        return Plan(tuple(pieces), join, duration, has_beat)
    wanted = max(last_note - MUSIC_ENDING_S, 0)
    tail = max((b for b in borders if join / 2 <= b <= wanted), default=max(wanted, join / 2))
    head = duration - (last_note - tail)
    if head <= join:
        return Plan(((max(last_note - duration, 0), last_note),), join, duration, has_beat)
    if head <= tail + SAME_S:
        end = next((b for b in borders if head - SAME_S <= b <= tail + SAME_S), head)
        if abs(end - tail) <= SAME_S:
            return Plan(((tail - head, last_note),), join, duration, has_beat)
        pieces = [(end - head, end)]
    else:
        end = _next_border(loop, borders, head) if has_beat else head
        pieces = _looped(loop, end)
        pieces[0] = (end - head, pieces[0][1])
    return Plan((*pieces, (tail, last_note)), join, duration, has_beat)


def _last_note(samples: Curve) -> float:
    step = round(LEVEL_STEP_S * RATE)
    levels = np.sqrt(np.mean(samples[: len(samples) // step * step].reshape(-1, step) ** 2, axis=1))
    heard = np.flatnonzero(levels > levels.max() * 10 ** (-MUSIC_END_BELOW_PEAK_DB / 20))
    if not len(heard):
        raise ValueError("the chosen part of the track is silent")
    return float((heard[-1] + 1) * step / RATE)


def _difference(samples: Curve, bar: float) -> Difference:
    """Return how unlike the sound around two seconds of the track is: the bar before them and the bar after them."""
    frames = np.abs(np.fft.rfft(samples[: len(samples) // FRAME * FRAME].reshape(-1, FRAME) * np.hanning(FRAME)))
    edges = np.unique(np.geomspace(1, frames.shape[1], BANDS + 1).astype(int))
    bands = np.log1p(np.add.reduceat(frames, edges[:-1], axis=1))
    size = max(round(bar * RATE / FRAME), SLICES)

    def shape(first: int) -> Curve | None:
        if first < 0 or first + size > len(bands):
            return None
        return np.array([part.mean(axis=0) for part in np.array_split(bands[first : first + size], SLICES)])

    def difference(one: float, other: float) -> float:
        found = []
        for shift in (-size, 0):
            a, b = shape(round(one * RATE / FRAME) + shift), shape(round(other * RATE / FRAME) + shift)
            if a is not None and b is not None:
                found.append(float(np.abs(a - b).mean()))
        return sum(found) / len(found) if found else float("inf")

    return difference


@lru_cache(maxsize=8)
def _plan(file: Path, changed_ns: int, start: float, duration: float, mode: str) -> Plan:
    samples = read_mono(file, start, 24 * 3600)
    try:
        beats = find_beats(samples)
        borders = beats.times[strongest_beat(beats.accents, BEATS_PER_BAR) :: BEATS_PER_BAR]
    except NoBeatError:
        borders = ()
    bar = float(np.median(np.diff(borders))) if len(borders) > 1 else 1.0
    return arrange(len(samples) / RATE, duration, mode, borders, _difference(samples, bar), _last_note(samples))


def plan(file: Path, start: float, duration: float, mode: str) -> Plan:
    """Read the track from ``start`` and plan how ``mode`` fills ``duration`` seconds with it."""
    return _plan(file, file.stat().st_mtime_ns, start, duration, mode)
