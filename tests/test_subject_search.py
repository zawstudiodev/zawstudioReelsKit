import unittest
from collections.abc import Sequence
from pathlib import Path
from unittest import mock

from reelskit.film.clip_layout import Window
from reelskit.film.clips import Source
from reelskit.film.subject_path import PathPoint
from reelskit.project.guided_clips import Use
from reelskit.project.people import Face, Look, Person, Shot, Sight
from reelskit.project.subject_search import Found, Span, search, spans

WHOLE = Window(0, 0, 1080, 1920, 768)
WIDE = Window(0, 0, 1080, 540, 270)
LEFT, RIGHT = Face(0.2, 0.4, 0.2), Face(0.8, 0.5, 0.2)
SOURCE = Source(Path("talk.mp4"), (1920, 1080), 20, shape=16 / 9)


def use(start: float, end: float, *windows: Window) -> Use:
    return Use(windows or (WHOLE,), start, end)


def still(face: Face, start: float, end: float) -> Person:
    return tuple(Sight(round(start + index / 10, 3), face) for index in range(round((end - start) * 10)))


def shot(start: float, end: float, *faces: Face) -> Shot:
    return Shot(start, end, tuple(still(face, start, end) for face in faces))


def found(*shots: Shot) -> Found:
    return Found("talk.mp4", (Span(shots[0].start, shots[-1].end),), shots, (0.32, 1))


class SpanTests(unittest.TestCase):
    def test_parts_get_a_margin_inside_the_video(self) -> None:
        self.assertEqual(spans([use(0.2, 2)], 10), [(0, 2.5)])
        self.assertEqual(spans([use(5.0004, 6.0001)], 6.25), [(4.5, 6.25)])

    def test_parts_that_meet_are_searched_once(self) -> None:
        self.assertEqual(spans([use(7, 8), use(1, 3), use(3.5, 4), use(1, 2)], 10), [(0.5, 4.5), (6.5, 8.5)])


class SearchTests(unittest.TestCase):
    def search(self, uses: Sequence[Use], cuts: Sequence[float] = ()) -> Found:
        def look(source: Source, start: float, end: float, find: object) -> tuple[list[Look], list[float]]:
            count = round((end - start) * 10)
            looks = [Look(round(start + index / 10, 3), (LEFT,)) for index in range(count)]
            return looks, [cut for cut in cuts if start < cut < end]

        with mock.patch("reelskit.project.subject_search.look", side_effect=look):
            return search("talk.mp4", SOURCE, uses, lambda picture, size: ())

    def test_smallest_view_of_all_places_counts(self) -> None:
        result = self.search([use(1, 2, WIDE, WHOLE), use(8, 9, WIDE)])
        self.assertEqual((result.spans, len(result.shots)), (((0.5, 2.5), (7.5, 9.5)), 2))
        self.assertAlmostEqual(result.view[0], 0.3164, 4)
        self.assertAlmostEqual(result.view[1], 540 / 1080 * 16 / 9)

    def test_shot_that_only_the_margin_shows_does_not_count(self) -> None:
        with mock.patch("reelskit.project.people._is_same_view", return_value=False):
            result = self.search([use(1, 3)], cuts=[0.8, 3.2])
        self.assertEqual([(part.start, part.end) for part in result.shots], [(0.8, 3.2)])


class ChoiceTests(unittest.TestCase):
    def test_one_person_needs_no_choice(self) -> None:
        alone = found(shot(0, 2, LEFT), shot(2, 4))
        self.assertEqual((alone.crowded, alone.is_empty, alone.is_open([])), ([], False, False))
        self.assertEqual(alone.followed([]), [still(LEFT, 0, 2), None])
        with self.assertRaisesRegex(ValueError, "^talk.mp4 never shows several people at the same time, leave"):
            alone.followed([1])

    def test_several_people_wait_for_a_choice(self) -> None:
        talk = found(shot(0, 2, LEFT, RIGHT), shot(2, 4, LEFT), shot(4, 6, LEFT, RIGHT))
        self.assertEqual((len(talk.crowded), talk.is_open([]), talk.is_open([2])), (2, True, False))
        self.assertEqual(talk.followed([2, 1]), [still(RIGHT, 0, 2), still(LEFT, 2, 4), still(LEFT, 4, 6)])
        self.assertEqual(talk.followed([2])[2], still(RIGHT, 4, 6))

    def test_wrong_choice_is_explained(self) -> None:
        talk = found(shot(0, 2, LEFT, RIGHT), shot(2, 4.5, LEFT, RIGHT))
        for numbers, message in (
            ([3], "^no person 3 from 0 to 2 s, use a number from 1 to 2$"),
            ([1, 0], "^no person 0 from 2 to 4.5 s, use a number from 1 to 2$"),
            ([1, 2, 1], "^--person needs one number for talk.mp4, or 2: one for each part with several people$"),
        ):
            with self.subTest(numbers), self.assertRaisesRegex(ValueError, message):
                talk.followed(numbers)
        with self.assertRaisesRegex(ValueError, "^--person needs one number for talk.mp4$"):
            found(shot(0, 2, LEFT, RIGHT)).followed([1, 2])


class SubjectTests(unittest.TestCase):
    def test_every_shot_after_the_first_starts_with_a_cut(self) -> None:
        subject = found(shot(1, 2, LEFT), shot(2, 3), shot(3.001, 4, RIGHT)).subject([])
        self.assertEqual(
            subject.points,
            (
                PathPoint(time=1, x=0.2, y=0.4),
                PathPoint(time=2, x=0.5, y=0.5, cut=True),
                PathPoint(time=3.001, x=0.8, y=0.5, cut=True),
            ),
        )
        self.assertEqual((subject.file, subject.searched), ("talk.mp4", ((1, 4),)))

    def test_long_parts_without_the_face_are_named(self) -> None:
        seen = still(LEFT, 1.5, 3) + still(LEFT, 3.8, 4) + still(LEFT, 5.5, 6)
        clip = found(Shot(0, 6.4, (seen,)), shot(6.4, 7), shot(7, 9))
        self.assertEqual(clip.lost([]), [(0, 1.5), (3.9, 5.5), (7, 9)])


if __name__ == "__main__":
    unittest.main()
