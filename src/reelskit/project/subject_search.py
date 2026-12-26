"""Finds the person that a crop follows, in the parts of a video that a film shows."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import pairwise
from math import ceil, floor
from typing import NamedTuple

from reelskit.film.clip_camera import filling
from reelskit.film.clips import Source
from reelskit.film.screen_zoom import Mark
from reelskit.film.subject_path import PathPoint, Subject
from reelskit.project.face_search import Finder, look
from reelskit.project.guided_clips import Use
from reelskit.project.people import MAX_GAP_S, Person, Shot, shots
from reelskit.project.subject_points import way

MARGIN_S = 0.5
TIME_DIGITS, PLACE_DIGITS = 3, 4
MIDDLE = (0.5, 0.5)


class Span(NamedTuple):
    """Part of a video in seconds."""

    start: float
    end: float


@dataclass(frozen=True, slots=True)
class Found:
    """People in the shown parts of a clip. ``view`` is the smallest share of its picture that a slot shows."""

    file: str
    spans: tuple[Span, ...]
    shots: tuple[Shot, ...]
    view: tuple[float, float]

    @property
    def crowded(self) -> list[Shot]:
        """Return the shots with several people, in which the author has to choose one."""
        return [shot for shot in self.shots if len(shot.people) > 1]

    @property
    def is_empty(self) -> bool:
        return not any(shot.people for shot in self.shots)

    def is_open(self, numbers: Sequence[int]) -> bool:
        """Tell if the author still has to choose a person."""
        return bool(self.crowded) and not numbers

    def followed(self, numbers: Sequence[int]) -> list[Person | None]:
        """Return who the crop follows in every shot. ``numbers`` is one for all crowded shots or one for each."""
        crowded = self.crowded
        if numbers and not crowded:
            raise ValueError(f"{self.file} never shows several people at the same time, leave --person out")
        if len(numbers) not in (1, len(crowded)):
            each = f", or {len(crowded)}: one for each part with several people" if len(crowded) > 1 else ""
            raise ValueError(f"--person needs one number for {self.file}{each}")
        chosen = iter(numbers if len(numbers) > 1 else [*numbers] * len(crowded))
        found: list[Person | None] = []
        for shot in self.shots:
            if len(shot.people) > 1:
                found.append(_numbered(shot, next(chosen)))
            else:
                found.append(shot.people[0] if shot.people else None)
        return found

    def subject(self, numbers: Sequence[int]) -> Subject:
        """Return the path of the crop. A shot without a face shows the middle of its picture."""
        points: list[PathPoint] = []
        for shot, person in zip(self.shots, self.followed(numbers), strict=True):
            marks = way(person, shot.start, shot.end, self.view) if person else [Mark(shot.start, *MIDDLE)]
            points += [_point(mark, cut=index == 0 and shot is not self.shots[0]) for index, mark in enumerate(marks)]
        return Subject(file=self.file, points=tuple(points), searched=self.spans)

    def lost(self, numbers: Sequence[int]) -> list[Span]:
        """Return the longer parts in which nobody finds the face that the crop follows."""
        found: list[Span] = []
        for shot, person in zip(self.shots, self.followed(numbers), strict=True):
            times = [shot.start, *(sight.time for sight in person or ()), shot.end]
            found += [Span(*part) for part in pairwise(times) if part[1] - part[0] > MAX_GAP_S]
        return found


def _numbered(shot: Shot, number: int) -> Person:
    if not 1 <= number <= len(shot.people):
        raise ValueError(
            f"no person {number} from {shot.start:g} to {shot.end:g} s, use a number from 1 to {len(shot.people)}"
        )
    return shot.people[number - 1]


def _point(mark: Mark, *, cut: bool) -> PathPoint:
    x, y = round(mark.x, PLACE_DIGITS), round(mark.y, PLACE_DIGITS)
    return PathPoint(time=round(mark.time, TIME_DIGITS), x=x, y=y, cut=cut)


def spans(uses: Iterable[Use], duration: float) -> list[Span]:
    """Return the parts of a video that a film shows, a little longer, so that the crop is on its way at both ends."""
    found: list[Span] = []
    for use in sorted(uses, key=lambda use: use.start):
        start, end = max(use.start - MARGIN_S, 0), min(use.end + MARGIN_S, duration)
        span = Span(floor(start * 1000) / 1000, ceil(end * 1000) / 1000)
        if found and span.start <= found[-1].end:
            found[-1] = Span(found[-1].start, max(found[-1].end, span.end))
        else:
            found.append(span)
    return found


def _is_shown(shot: Shot, uses: Iterable[Use]) -> bool:
    return any(shot.start < use.end and use.start < shot.end for use in uses)


def search(file: str, source: Source, uses: Sequence[Use], find: Finder) -> Found:
    """Find the people in every part of a video that the film shows."""
    parts = spans(uses, source.duration)
    seen = [
        shot
        for part in parts
        for shot in shots(*look(source, *part, find), part.end, source.shape)
        if _is_shown(shot, uses)
    ]
    views = [filling(window, source.shape) for use in uses for window in use.windows]
    wide, high = map(min, zip(*views, strict=True))
    return Found(file, tuple(parts), tuple(seen), (wide, high))
