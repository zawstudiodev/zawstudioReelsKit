import unittest
from collections.abc import Callable, Iterable
from itertools import pairwise

from reelskit.film.moves import Ease, Step, track
from reelskit.film.screen_zoom import Mark
from reelskit.project.people import Face, Person, Sight
from reelskit.project.subject_points import way

VIEW = (0.32, 1.0)


def person(place: Callable[[float], float], times: Iterable[float]) -> Person:
    return tuple(Sight(round(time, 3), Face(place(time), 0.4, 0.2)) for time in times)


def tenths(end: float, start: float = 0) -> list[float]:
    return [start + index / 10 for index in range(round((end - start) * 10))]


def crop(marks: list[Mark], time: float) -> float:
    """Return where the camera of a film looks at this time."""
    if len(marks) == 1:
        return marks[0].x
    steps = [Step(old.time, new.time - old.time, None, Ease.FLOWING) for old, new in pairwise(marks)]
    return track([mark.x for mark in marks], steps).at(time)


class WayTests(unittest.TestCase):
    def test_person_who_sways_gets_a_crop_that_stands_still(self) -> None:
        found = way(person(lambda time: 0.5 + 0.012 * (-1) ** round(time * 10), tenths(8)), 0, 8, VIEW)
        self.assertEqual([(mark.time, round(mark.x, 2)) for mark in found], [(0, 0.5)])

    def test_walking_person_stays_in_the_middle_with_few_points(self) -> None:
        def place(time: float) -> float:
            return 0.2 + 0.1 * min(max(time - 1, 0), 6)

        found = way(person(place, tenths(9)), 0, 9, VIEW)
        self.assertLessEqual(len(found), 8)
        for time in tenths(9):
            self.assertLess(abs(crop(found, time) - place(time)) / VIEW[0], 0.12)
        self.assertLess(crop(found, 0.5), 0.23)

    def test_crop_rests_before_and_after_a_step_to_the_side(self) -> None:
        found = way(person(lambda time: 0.3 if time < 3 else 0.6, tenths(6)), 0, 6, VIEW)
        self.assertEqual({round(crop(found, time), 6) for time in tenths(2.5)}, {round(found[0].x, 6)})
        self.assertEqual({round(crop(found, time), 6) for time in tenths(6, 3.6)}, {round(found[-1].x, 6)})
        self.assertAlmostEqual(crop(found, 3), 0.45, delta=0.04)

    def test_missing_faces_are_bridged(self) -> None:
        times = [*tenths(2), *tenths(6, 4)]
        found = way(person(lambda time: 0.2 + 0.1 * time, times), 0, 6, VIEW)
        self.assertAlmostEqual(crop(found, 3), 0.5, delta=0.03)

    def test_points_stay_inside_their_shot(self) -> None:
        found = way(person(lambda time: 0.2 + 0.1 * time, tenths(4, 2)), 1.95, 4.2, VIEW)
        self.assertEqual(found[0].time, 1.95)
        self.assertLess(found[-1].time, 4.2)
        self.assertGreater(found[-1].time, 4)

    def test_one_picture_gives_one_point(self) -> None:
        self.assertEqual(way(person(lambda _: 0.7, [3]), 3, 3.02, VIEW), [Mark(3, 0.7, 0.4)])
