"""Make music as long as a film. It is repeated or shortened between two places that sound alike."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from reelskit.sound import likeness
from reelskit.sound.beats import RATE, Curve, NoBeatError, find_beats, halved, strongest_beat
from reelskit.sound.synth import SR, Audio

BEATS_PER_BAR = 4
MIN_SOUND_S = 5.0
MIN_REPEAT_S = 2.0
MIN_PART_S = 1.0
CROSSFADE_S = 0.05
SOFT_CROSSFADE_S = 1.5
BEFORE_HIT_S = 0.015
REACH_S = 2.0
GRID_S = 0.25
JOIN_COST_DB = 0.5
LATE_START_COST_DB = 1.0
SHORT_PART_COST_DB = 100.0
WORSE_DB = 12.0
FAINT_DB = -50.0
FADING_DB = -20.0
LAST_PART_S = 8.0
SILENT_END_S = 0.5
START_FADE_S = 0.01
CUT_FADE_S = 0.3
MISSING_S = 0.05
ALIGN_S = 0.03
COMPARED_S = 0.5
SAME_SOUND = 0.5


@dataclass(frozen=True, slots=True)
class Join:
    """Second ``at`` of the fitted music, where it goes from the second ``leave`` of the track to ``enter``."""

    at: float
    leave: float
    enter: float


@dataclass(frozen=True, slots=True)
class Plan:
    """Part of a track from ``start`` to ``end`` that goes ``times`` times from ``leave`` to ``enter``.

    ``steady`` says that the joins stand on bars. ``difference`` is how many dB the two places differ on average.
    """

    start: float
    end: float
    leave: float = 0
    enter: float = 0
    times: int = 0
    steady: bool = True
    difference: float = 0

    @property
    def joins(self) -> tuple[Join, ...]:
        first, again = self.leave - self.start, self.leave - self.enter
        return tuple(Join(first + again * number, self.leave, self.enter) for number in range(self.times))

    @property
    def crossfade(self) -> float:
        parts = (self.leave - self.start, self.end - self.enter, abs(self.leave - self.enter))
        return min(CROSSFADE_S if self.steady else SOFT_CROSSFADE_S, min(parts) / 2)


@dataclass(frozen=True, slots=True)
class Pairs:
    """Places to leave a track and to enter it again, with the number of joins that each pair needs."""

    leave: Curve
    enter: Curve
    times: Curve


@dataclass(frozen=True, slots=True)
class Track:
    """What is known about music. Its last note dies away between ``fading`` and ``faint``."""

    mono: Curve
    fading: float
    faint: float
    bars: Curve | None

    @property
    def grid(self) -> Curve:
        """Return where a join can stand. Without bars, the start is left out, because a long crossfade needs it."""
        if self.bars is not None:
            return self.bars
        result: Curve = np.arange(min(SOFT_CROSSFADE_S, self.faint / 4), self.faint, GRID_S)
        return result

    @property
    def reach(self) -> float:
        return REACH_S if self.bars is None else float(np.median(np.diff(self.bars)))

    def ranges(self, seconds: float, ending: bool, pairs: Pairs) -> tuple[Curve, Curve]:
        """Return where the music starts and ends in the track, so that it lasts ``seconds`` with these joins.

        An ending first gives up the last breath of its last note, and only then the start of the music.
        """
        added = pairs.times * (pairs.leave - pairs.enter)
        if not ending:
            return np.zeros_like(added), seconds - added
        rest = self.faint + added - seconds
        cut = np.minimum(rest, self.faint - self.fading)
        return rest - cut, self.faint - cut


def _bars(mono: Curve) -> Curve | None:
    """Return the first beat of every bar, and the end of a track that stops where the next bar would start."""
    try:
        beats = find_beats(mono)
    except NoBeatError:
        return None
    seconds = len(mono) / RATE
    times = beats.times[strongest_beat(beats.accents, BEATS_PER_BAR) :: BEATS_PER_BAR]
    following = times[-1] + BEATS_PER_BAR * 60 / beats.bpm
    bars = np.array([*times, seconds] if abs(following - seconds) < 2 * CROSSFADE_S else times)
    return bars if len(bars) > 1 else None


def _ends(mono: Curve) -> tuple[float, float]:
    """Return when the last note begins to die away and when nothing of it is left."""
    size = round(likeness.STEP_S * RATE)
    blocks = mono[: len(mono) // size * size].reshape(-1, size)
    levels = 10 * np.log10(np.maximum(np.square(blocks).mean(axis=1), 1e-12))
    faint = int(np.flatnonzero(levels > levels.max() + FAINT_DB)[-1])
    last = levels[max(faint - round(LAST_PART_S / likeness.STEP_S), 0) : faint + 1]
    fading = faint - int(np.argmax(last[::-1] > last.max() + FADING_DB))
    return (fading + 1) * likeness.STEP_S, (faint + 1) * likeness.STEP_S


def _mono(sound: Audio) -> Curve:
    mono = halved(sound)
    if len(mono) < MIN_SOUND_S * RATE:
        raise ValueError(f"it has only {len(mono) / RATE:.2f} s of sound, and fit needs at least {MIN_SOUND_S:g} s")
    if not mono.any():
        raise ValueError("it is silent")
    return mono


def _pairs(track: Track, seconds: float, ending: bool) -> Pairs:
    """Return the track without a join, then every pair of places that can make it longer or shorter.

    A loop never plays past the place that it leaves. An ending repeats a part, or jumps ahead once.
    """
    grid, missing = track.grid, seconds - track.faint
    if missing > 0:
        leave, enter = (places.ravel() for places in np.meshgrid(grid, grid))
        useful = leave - enter >= (GRID_S if track.bars is not None else min(MIN_REPEAT_S, track.faint / 2))
        leave, enter = leave[useful], enter[useful]
        wanted = np.full_like(leave, missing) if ending else seconds - leave
        times = np.ceil(np.round(wanted / (leave - enter), 6))
    else:
        leave, enter = (places.ravel() for places in np.meshgrid(grid[grid < seconds], grid[grid > -missing]))
        useful = (enter > leave) & (enter - leave <= -missing)
        leave, enter = leave[useful], enter[useful]
        times = np.ones_like(leave)
    return Pairs(*(np.concatenate([[0], values]) for values in (leave, enter, times)))


def _costs(track: Track, seconds: float, ending: bool, pairs: Pairs) -> Curve:
    """Return the cost of every pair before its sound is compared. A very short part is the last choice."""
    start, end = track.ranges(seconds, ending, pairs)
    shortest = min(MIN_PART_S, track.faint / 4)
    last = np.full_like(end, track.fading) if ending else end
    part = np.minimum(pairs.leave - start, last - pairs.enter)
    part[0] = shortest if start[0] >= 0 and end[0] <= track.faint + (SILENT_END_S if ending else 0) else 0
    costs = JOIN_COST_DB * pairs.times + LATE_START_COST_DB * start + SHORT_PART_COST_DB * (part < shortest)
    return np.where(part > 0, costs, np.inf)


def _shift(mono: Curve, leave: float, enter: float) -> float:
    """Return how far to move ``enter`` so that the waves of both places meet, when they really are the same sound."""
    reach, most = round(COMPARED_S * RATE), round(ALIGN_S * RATE)
    padded = np.pad(mono, reach + most)
    before, after = round(leave * RATE) + most, round(enter * RATE)
    old, new = padded[before : before + 2 * reach], padded[after : after + 2 * (reach + most)]
    energy = np.cumsum(np.pad(np.square(new), (1, 0)))
    scale = np.sqrt(np.square(old).sum() * np.maximum(energy[2 * reach :] - energy[: -2 * reach], 1e-12))
    match = np.correlate(new, old, "valid") / np.maximum(scale, 1e-12)
    best = int(np.argmax(match))
    return (best - most) / RATE if match[best] >= SAME_SOUND else 0


def _count(track: Track, seconds: float, ending: bool, leave: float, enter: float) -> int:
    """Count the repeats again, because a shift of some milliseconds adds up in a long film."""
    wanted = seconds - (track.faint if ending else leave)
    return max(math.ceil((wanted - MISSING_S) / (leave - enter)), 1)


def choose(track: Track, seconds: float, ending: bool) -> Plan:
    """Choose the joins whose two places sound most alike. Fewer joins and an early start count too."""
    pairs = _pairs(track, seconds, ending)
    costs = _costs(track, seconds, ending, pairs)
    if np.isinf(costs).all():
        raise ValueError("it has no two places that a join could connect, choose another track or remove fit")
    near = np.flatnonzero(costs <= costs.min() + WORSE_DB)
    differences = np.zeros(len(near))
    if near[-1] > 0:
        levels = likeness.notes(track.mono)
        compared = likeness.between(levels, pairs.leave[near], pairs.enter[near], track.reach)
        differences = np.where(pairs.times[near] > 0, compared, 0)
    row = int(np.argmin(costs[near] + differences))
    leave, enter, times = (float(values[near[row]]) for values in (pairs.leave, pairs.enter, pairs.times))
    enter += _shift(track.mono, leave, enter) if times else 0
    leave, enter = leave - min(enter, 0), max(enter, 0)
    times = _count(track, seconds, ending, leave, enter) if leave > enter else times
    start, end = track.ranges(seconds, ending, Pairs(*(np.array([value]) for value in (leave, enter, times))))
    steady = track.bars is not None
    return Plan(float(start[0]), float(end[0]), leave, enter, int(times), steady, float(differences[row]))


def _part(sound: Audio, first: int, length: int) -> Audio:
    """Return samples of a sound, with silence where it has none."""
    result = np.zeros((length, sound.shape[1]))
    start, end = max(first, 0), min(first + length, len(sound))
    if end > start:
        result[start - first : end - first] = sound[start:end]
    return result


def _crossfaded(old: Audio, new: Audio) -> Audio:
    """Go from one sound to another at an even level, whether they are the same wave or have nothing in common."""
    angle = np.linspace(0, np.pi / 2, len(old))[:, None]
    match = (old * new).sum() / max(np.sqrt(np.square(old).sum() * np.square(new).sum()), 1e-12)
    louder = np.sqrt(1 + 2 * max(match, 0) * np.cos(angle) * np.sin(angle))
    result: Audio = (old * np.cos(angle) + new * np.sin(angle)) / louder
    return result


def _play(sound: Audio, plan: Plan, seconds: float) -> Audio:
    """Put the parts of a track together. A crossfade ends just before the hit that starts the next part."""
    width, before = round(plan.crossfade * SR), min(BEFORE_HIT_S, plan.enter)
    joins = plan.joins
    edges = [0, *(round((join.at - before) * SR) for join in joins), round(seconds * SR)]
    offsets = [round(plan.start * SR), *(round(join.enter * SR) - round(join.at * SR) for join in joins)]
    result = np.zeros((edges[-1], sound.shape[1]))
    for number, (first, offset) in enumerate(zip(edges, offsets, strict=False)):
        result[first : edges[number + 1]] = _part(sound, first + offset, edges[number + 1] - first)
        if number:
            old, new = (_part(sound, first - width + place, width) for place in (offsets[number - 1], offset))
            result[first - width : first] = _crossfaded(old, new)
    return result


def fit(sound: Audio, seconds: float, ending: bool) -> tuple[Audio, Plan]:
    """Return stereo music that lasts ``seconds``, and where its parts come from.

    Without ``ending`` it stops in the middle of the music, and a track that is long enough stays as it is.
    """
    mono = _mono(sound)
    fading, faint = _ends(mono)
    if not ending and faint >= seconds:
        return _part(sound, 0, round(seconds * SR)), Plan(0, seconds)
    plan = choose(Track(mono, fading, faint, _bars(mono)), seconds, ending)
    result = _play(sound, plan, seconds)
    if plan.start > 0:
        size = round(START_FADE_S * SR)
        result[:size] *= np.linspace(0, 1, size)[:, None]
    if ending and plan.end < faint:
        size = min(round(CUT_FADE_S * SR), len(result))
        result[-size:] *= np.linspace(1, 0, size)[:, None]
    return result, plan
