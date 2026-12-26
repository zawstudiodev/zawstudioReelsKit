"""Joins the faces of many pictures into people, and says who is there in every shot."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import pairwise, product
from math import hypot, inf
from statistics import median

MAX_GAP_S = 1.0
REACH = 1.5
WALK = 8
SAME_PLACE = 0.5
MIN_LOOKS = 5
BACKGROUND_SHARE = 0.4


@dataclass(frozen=True, slots=True)
class Face:
    """Middle of a face as shares of the width and the height of the picture. ``size`` is a share of the height."""

    x: float
    y: float
    size: float

    def distance(self, other: Face, shape: float) -> float:
        """Return how far apart two faces are, counted in heights of the larger one."""
        return hypot((self.x - other.x) * shape, self.y - other.y) / max(self.size, other.size)


@dataclass(frozen=True, slots=True)
class Look:
    """Faces in the picture that a video shows at ``time``."""

    time: float
    faces: tuple[Face, ...]


@dataclass(frozen=True, slots=True)
class Sight:
    """One person at one time."""

    time: float
    face: Face


type Person = tuple[Sight, ...]


@dataclass(frozen=True, slots=True)
class Shot:
    """Part of a video without a cut. The people stand in it from left to right."""

    start: float
    end: float
    people: tuple[Person, ...]


def middle(person: Person) -> Face:
    """Return the usual place and size of a person in a shot."""
    faces = [sight.face for sight in person]
    return Face(median(face.x for face in faces), median(face.y for face in faces), median(face.size for face in faces))


def _nearest_first(ends: Sequence[Sight], faces: Sequence[Face], shape: float) -> list[tuple[int, int]]:
    """Return the pairs of a way and a face that can belong together, the nearest pair first."""
    found = [
        (distance, way, face)
        for (way, end), (face, other) in product(enumerate(ends), enumerate(faces))
        if (distance := end.face.distance(other, shape)) <= REACH
    ]
    return [(way, face) for _, way, face in sorted(found)]


def _ways(looks: Iterable[Look], shape: float) -> list[list[Sight]]:
    """Follow every face from picture to picture. A way ends when its face is not found for a while."""
    ways: list[list[Sight]] = []
    for look in looks:
        open_ways = [way for way in ways if look.time - way[-1].time <= MAX_GAP_S]
        free = dict(enumerate(look.faces))
        for way, face in _nearest_first([way[-1] for way in open_ways], look.faces, shape):
            if face in free and open_ways[way][-1].time < look.time:
                open_ways[way].append(Sight(look.time, free.pop(face)))
        ways += [[Sight(look.time, face)] for face in free.values()]
    return ways


def _joined(ways: Iterable[Sequence[Sight]], shape: float, speed: float) -> list[Sequence[Sight]]:
    """Give a later way to the nearest person who is not in the picture any more, because a turned head is lost.

    ``speed`` says how many heights of a face the person can go in a second meanwhile.
    """
    people: list[list[Sight]] = []
    for way in sorted(ways, key=lambda way: way[0].time):
        time, face = way[0].time, way[0].face
        away = [
            (face.distance(end.face, shape), index)
            for index, end in enumerate(person[-1] for person in people)
            if end.time < time and face.distance(end.face, shape) <= REACH + speed * (time - end.time)
        ]
        if away:
            people[min(away)[1]].extend(way)
        else:
            people.append(list(way))
    return [*people]


def people_in(looks: Sequence[Look], shape: float) -> tuple[Person, ...]:
    """Return the people of one shot from left to right, without short mistakes and small faces in the background.

    People who are never in the picture together count as one, because the crop can follow each of them.
    """
    enough = min(MIN_LOOKS, (len(looks) + 1) // 2)
    known = _joined([way for way in _ways(looks, shape) if len(way) >= enough], shape, WALK)
    people = [tuple(person) for person in _joined(known, shape, inf)]
    largest = max((middle(person).size for person in people), default=0)
    near = [person for person in people if middle(person).size >= BACKGROUND_SHARE * largest]
    return tuple(sorted(near, key=lambda person: middle(person).x))


def _is_same_view(before: Look, after: Look, shape: float) -> bool:
    """Tell if all faces stay in their places, so a flash of light looked like a cut."""
    return 0 < len(before.faces) == len(after.faces) and all(
        min(face.distance(other, shape) for other in after.faces) <= SAME_PLACE for face in before.faces
    )


def shots(looks: Sequence[Look], cuts: Iterable[float], end: float, shape: float) -> list[Shot]:
    """Split the pictures of a searched part at its cuts and find the people of every shot."""
    parts = [(looks[0].time, [looks[0]])]
    known = sorted(cuts)
    for before, after in pairwise(looks):
        cut = next((cut for cut in known if before.time < cut <= after.time), None)
        if cut is None or _is_same_view(before, after, shape):
            parts[-1][1].append(after)
        else:
            parts.append((cut, [after]))
    borders = [*(start for start, _ in parts), end]
    return [Shot(*border, people_in(seen, shape)) for border, (_, seen) in zip(pairwise(borders), parts, strict=True)]
