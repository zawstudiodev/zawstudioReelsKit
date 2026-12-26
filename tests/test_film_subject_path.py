import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from reelskit.film.clip_camera import Aim
from reelskit.film.moves import Ease
from reelskit.film.screen_zoom import Clock
from reelskit.film.subject_path import PathPoint, ReframeFile, Subject, load
from reelskit.schema import SpecError

FILE = "work/assets/video/walk.mp4"
CLOCK = Clock(from_s=2, fps=30)


def subject(*points: tuple[float, float], cuts: tuple[float, ...] = (), **entry: Any) -> Subject:
    marks = tuple(PathPoint(time=time, x=x, y=0.4, cut=time in cuts) for time, x in points)
    return Subject(file=FILE, points=marks, **entry)


class CameraTests(unittest.TestCase):
    def test_crop_moves_from_point_to_point(self) -> None:
        camera = subject((2, 0.2), (3, 0.5), (5, 0.6)).camera(CLOCK, 120)
        self.assertEqual(camera.first, Aim(0.2, 0.4))
        self.assertEqual(
            [(step.start, step.frames, step.state.x) for step in camera.steps], [(0, 30, 0.5), (30, 60, 0.6)]
        )
        self.assertEqual({step.ease for step in camera.steps}, {Ease.FLOWING})

    def test_crop_jumps_only_with_the_picture_of_a_cut(self) -> None:
        points = ((2, 0.2), (3.004, 0.8), (4, 0.7))
        first, second = subject(*points, cuts=(3.004,)).camera(CLOCK, 120).steps
        self.assertGreater(first.start, 29)
        self.assertEqual((first.start + first.frames, first.state.x, first.ease), (30, 0.8, Ease.EVEN))
        self.assertEqual((second.start, second.ease), (30, Ease.FLOWING))

    def test_point_right_after_a_cut_waits_until_the_cut_is_shown(self) -> None:
        cut, later, last = subject((2, 0.2), (3.02, 0.8), (3.021, 0.5), (4, 0.7), cuts=(3.02,)).camera(CLOCK, 120).steps
        self.assertEqual(cut.start + cut.frames, 31)
        self.assertGreater(later.frames, 0)
        self.assertGreaterEqual(later.start, 31)
        self.assertEqual(last.start + last.frames, 60)

    def test_scene_uses_only_the_points_around_it(self) -> None:
        way = subject(*((time, time / 10) for time in range(10)))
        camera = way.camera(CLOCK, 45)
        self.assertEqual(camera.first, Aim(0, 0.4))
        self.assertEqual([step.start for step in camera.steps], [-60, -30, 0, 30, 60])
        self.assertEqual(way.camera(Clock(20, 30), 45).first, Aim(0.8, 0.4))

    def test_one_point_is_a_fixed_crop(self) -> None:
        camera = subject((7, 0.3)).camera(CLOCK, 120)
        self.assertEqual((camera.first, camera.steps), (Aim(0.3, 0.4), ()))


class SearchedTests(unittest.TestCase):
    def test_only_the_searched_parts_count(self) -> None:
        found = subject((1, 0.5), searched=((0, 4.5), (8, 9)))
        for start, end, is_searched in (
            (0, 4.5, True),
            (1, 2, True),
            (3, 5, False),
            (8, 9.005, True),
            (5, 6, False),
        ):
            with self.subTest(start=start, end=end):
                self.assertEqual(found.is_searched(start, end), is_searched)

    def test_path_written_by_hand_needs_no_search(self) -> None:
        self.assertTrue(subject((1, 0.5)).is_searched(0, 99))


class FileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "reframe.json"

    def load(self, **entry: Any) -> ReframeFile:
        point = {"time": 1, "x": 0.2, "y": 0.3}
        self.path.write_text(json.dumps({"clips": [{"file": FILE, "points": [point]} | entry]}), encoding="utf-8")
        return load(self.path)

    def test_path_of_a_clip_is_found_however_its_file_is_written(self) -> None:
        found = self.load(searched=[[0, 4]])
        self.assertEqual(found.subject(f"./{FILE}"), found.clips[0])
        self.assertEqual(found.clips[0].searched, ((0, 4),))
        self.assertIsNone(found.subject("work/assets/video/other.mp4"))

    def test_film_without_a_file_has_no_paths(self) -> None:
        self.assertEqual(load(self.path), ReframeFile(()))

    def test_wrong_values_are_explained(self) -> None:
        point = {"time": 1, "x": 0.2, "y": 0.3}
        for entry, message in (
            ({"points": []}, "needs at least one point"),
            ({"points": [point, point]}, "the times of points must grow"),
            ({"points": [point | {"x": 1.1}]}, "points item 1: x and y must be from 0 to 1, so divide pixels by"),
            ({"points": [point | {"time": -1}]}, "points item 1: time cannot be negative"),
            ({"points": [point | {"zoom": 2}]}, "points item 1: unknown fields: zoom"),
            ({"points": [point | {"cut": 1}]}, "points item 1: cut must be true or false"),
            ({"searched": [[2, 1]]}, "searched: every part needs its start and a later end"),
            ({"searched": [[-1, 1]]}, "searched: every part needs its start and a later end"),
        ):
            with self.subTest(message), self.assertRaisesRegex(SpecError, rf"reframe\.json: clips item 1: {message}"):
                self.load(**entry)
        self.path.write_text(json.dumps({"clips": [{"file": name, "points": [point]} for name in ("a", "./a")]}))
        with self.assertRaisesRegex(SpecError, r"reframe\.json: a has two entries, join them"):
            load(self.path)
