import unittest
from collections.abc import Iterable, Sequence

from reelskit.project.people import Face, Look, Person, Sight, middle, people_in, shots

SHAPE = 16 / 9
LEFT, RIGHT = Face(0.2, 0.4, 0.2), Face(0.8, 0.4, 0.2)


def looks(*rows: Sequence[Face], start: float = 0) -> list[Look]:
    """Return one look for every row, ten in a second."""
    return [Look(round(start + index / 10, 3), tuple(faces)) for index, faces in enumerate(rows)]


def walk(xs: Iterable[float], y: float = 0.4, size: float = 0.2) -> list[Face]:
    return [Face(x, y, size) for x in xs]


def places(person: Person) -> list[float]:
    return [round(sight.face.x, 3) for sight in person]


class PeopleTests(unittest.TestCase):
    def test_people_who_pass_each_other_stay_apart(self) -> None:
        there, back = (
            walk([0.1 + 0.02 * step for step in range(40)]),
            walk([0.9 - 0.02 * step for step in range(40)], 0.8),
        )
        rows = [pair if index % 2 else pair[::-1] for index, pair in enumerate(zip(there, back, strict=True))]
        first, second = people_in(looks(*rows), SHAPE)
        self.assertEqual({sight.face.y for sight in first}, {sight.face.y for sight in second} ^ {0.4, 0.8})
        self.assertEqual({len(first), len(second)}, {40})

    def test_people_are_counted_from_left_to_right(self) -> None:
        for row in ([LEFT, RIGHT], [RIGHT, LEFT]):
            self.assertEqual([places(person)[0] for person in people_in(looks(*[row] * 6), SHAPE)], [0.2, 0.8])

    def test_face_that_is_lost_for_a_moment_is_the_same_person(self) -> None:
        for gap in (3, 15):
            rows = [[LEFT]] * 8 + [[]] * gap + [walk([0.3])] * 8
            self.assertEqual([len(person) for person in people_in(looks(*rows), SHAPE)], [16])

    def test_second_face_next_to_the_first_is_another_person(self) -> None:
        rows = [[LEFT]] * 8 + [[RIGHT]] * 20 + [[LEFT, RIGHT]] * 8
        self.assertEqual([len(person) for person in people_in(looks(*rows), SHAPE)], [16, 28])

    def test_mistakes_and_people_in_the_background_do_not_count(self) -> None:
        small = Face(0.5, 0.2, 0.07)
        rows = [[LEFT, small, *([RIGHT] if index in (3, 4) else [])] for index in range(20)]
        self.assertEqual([len(person) for person in people_in(looks(*rows), SHAPE)], [20])
        self.assertEqual(people_in(looks([], [], []), SHAPE), ())

    def test_short_shot_needs_a_face_in_half_of_its_pictures(self) -> None:
        self.assertEqual(len(people_in(looks([LEFT], [], [LEFT]), SHAPE)), 1)
        self.assertEqual(len(people_in(looks([], [], [LEFT]), SHAPE)), 0)

    def test_usual_place_of_a_person_ignores_a_jump(self) -> None:
        person = tuple(Sight(index, face) for index, face in enumerate(walk([0.2, 0.21, 0.9, 0.22, 0.23])))
        self.assertEqual(middle(person), Face(0.22, 0.4, 0.2))


class ShotTests(unittest.TestCase):
    def test_every_cut_starts_a_new_shot_with_its_own_people(self) -> None:
        rows = [[LEFT]] * 10 + [[LEFT, RIGHT]] * 10 + [[]] * 10
        found = shots(looks(*rows, start=2), [2.951, 4.0], 5.2, SHAPE)
        self.assertEqual([(shot.start, shot.end) for shot in found], [(2, 2.951), (2.951, 4.0), (4.0, 5.2)])
        self.assertEqual([len(shot.people) for shot in found], [1, 2, 0])

    def test_flash_that_moves_nobody_is_not_a_cut(self) -> None:
        rows = [[LEFT, RIGHT]] * 5 + [[RIGHT, LEFT]] * 5
        self.assertEqual(len(shots(looks(*rows), [0.5], 1, SHAPE)), 1)
        rows = [[LEFT]] * 5 + [[Face(0.2, 0.4, 0.08)]] * 5
        self.assertEqual(len(shots(looks(*rows), [0.5], 1, SHAPE)), 1)

    def test_cut_to_the_same_place_without_faces_counts(self) -> None:
        self.assertEqual(len(shots(looks([], [], []), [0.1], 0.3, SHAPE)), 2)
        self.assertEqual(len(shots(looks([LEFT], [LEFT, RIGHT]), [0.1], 0.2, SHAPE)), 2)
