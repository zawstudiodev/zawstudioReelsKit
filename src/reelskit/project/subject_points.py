"""Turns the places of a person into few points for a crop that moves calmly, and only when it has to."""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Callable, Iterable, Iterator, Sequence
from itertools import pairwise
from math import ceil
from operator import attrgetter

from reelskit.film.moves import Ease, Step, track
from reelskit.film.screen_zoom import Mark
from reelskit.project.people import Face, Person

REST_SHARE = 0.1
TOLERANCE_SHARE = 0.02
STEP_S = 0.1
CALM_STEPS = 3
ROUNDING = 1e-6
AXES: tuple[Callable[[Face | Mark], float], ...] = (attrgetter("x"), attrgetter("y"))


def _pulled(place: float, goals: Iterable[float], reach: float) -> Iterator[float]:
    """Follow a subject like something on a rope: it rests until the subject is further away than the rope reaches."""
    for goal in goals:
        place = min(max(place, goal - reach), goal + reach)
        yield place


def _calm(places: Sequence[float], view: float) -> list[float]:
    """Return a way that rests while the subject only moves a little, and has no sudden turns.

    A rope is always late. The mean of one that goes forwards in time and one that goes backwards is not. Each of them
    starts where the other one ends, because the subject can be at any side of its resting place there.
    """
    reach = REST_SHARE * view / 2
    *_, end = _pulled(places[0], places, reach)
    early = list(_pulled(end, reversed(places), reach))
    late = _pulled(early[-1], places, reach)
    way = [(first + second) / 2 for first, second in zip(late, reversed(early), strict=True)]
    parts = (
        way[index - side : index + side + 1]
        for index in range(len(way))
        for side in [min(CALM_STEPS, index, len(way) - 1 - index)]
    )
    return [sum(part) / len(part) for part in parts]


def _place(person: Person, time: float, axis: Callable[[Face | Mark], float]) -> float:
    """Return where a person is. Where the face was not found, the way between two sights is straight."""
    later = bisect_right(person, time, key=attrgetter("time"))
    before, after = person[max(later - 1, 0)], person[min(later, len(person) - 1)]
    share = min(max((time - before.time) / (after.time - before.time), 0), 1) if after.time > before.time else 0
    return axis(before.face) + share * (axis(after.face) - axis(before.face))


def _apart(mark: Mark, x: float, y: float, view: tuple[float, float]) -> float:
    """Return how far a mark is from a place, as a share of what the crop shows."""
    return max(abs(mark.x - x) / view[0], abs(mark.y - y) / view[1])


def _missed(marks: Sequence[Mark], knots: Sequence[int], view: tuple[float, float]) -> list[int]:
    """Return the mark between each two points that the camera would miss the most with only these points."""
    pairs = list(pairwise(knots))
    steps = [Step(marks[a].time, marks[b].time - marks[a].time, None, Ease.FLOWING) for a, b in pairs]
    x, y = (track([axis(marks[knot]) for knot in knots], steps) for axis in AXES)
    errors = [_apart(mark, x.at(mark.time), y.at(mark.time), view) for mark in marks]
    farthest = [max(range(a + 1, b), key=errors.__getitem__) for a, b in pairs if b - a > 1]
    return [index for index in farthest if errors[index] > TOLERANCE_SHARE]


def _simplified(marks: Sequence[Mark], view: tuple[float, float]) -> list[Mark]:
    """Keep only the points that the camera needs to stay near the way, so that a person can correct them."""
    knots = sorted({0, len(marks) - 1})
    while missed := _missed(marks, knots, view):
        knots = sorted(knots + missed)
    return [marks[knot] for knot in knots]


def _resting(marks: Sequence[Mark], view: tuple[float, float]) -> list[Mark]:
    """Let the crop stand still between two points that are nearly the same, and leave out points without a use."""
    found = [marks[0]]
    for mark in marks[1:]:
        last = found[-1]
        rests = _apart(mark, last.x, last.y, view) <= TOLERANCE_SHARE
        found.append(Mark(mark.time, last.x, last.y) if rests else mark)
    places = [(mark.x, mark.y) for mark in found]
    around = zip([None, *places], [*places[1:], places[-1]], strict=False)
    return [
        mark for mark, place, (before, after) in zip(found, places, around, strict=True) if not before == place == after
    ]


def way(person: Person, start: float, end: float, view: tuple[float, float]) -> list[Mark]:
    """Return the points of a person before the ``end`` of a shot. ``view`` is the part of the picture in the crop."""
    times = [start + number * STEP_S for number in range(ceil((end - start) / STEP_S - ROUNDING))]
    x, y = (
        _calm([_place(person, time, axis) for time in times], share) for axis, share in zip(AXES, view, strict=True)
    )
    marks = [Mark(*mark) for mark in zip(times, x, y, strict=True)]
    return _resting(_simplified(marks, view), view)
