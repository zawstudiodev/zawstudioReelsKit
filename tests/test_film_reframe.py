import json
import tempfile
import unittest
import unittest.mock as mock
from collections.abc import Sequence
from itertools import pairwise
from pathlib import Path

from reelskit.cli.reframe import use_path
from reelskit.film.reframe import TwoPeopleError, camera_path, face_detector, subject
from reelskit.film.scene import Clip
from reelskit.film.speed import Speed
from reelskit.film.window import keys, points_of, saved_path, window_filters
from reelskit.standards import (
    FOLLOW_DEAD_ZONE,
    FOLLOW_SHAPE,
    FOLLOW_TOLERANCE,
    MAX_FOLLOW_POINTS,
    SAFE_MARGIN,
)

SCREEN = (1920, 1080)
PHONE = (1080, 1920)
WINDOW = 1080 * FOLLOW_SHAPE


def walking(seconds: float = 8) -> list[tuple[float, float, float]]:
    return [(step / 4, 200 + step / 4 * 190, 500) for step in range(int(seconds * 4) + 1)]


def camera_at(path: Sequence[tuple[float, float, float]], second: float) -> float:
    for (start, first, _), (end, last, _) in pairwise(path):
        if start <= second <= end:
            return first + (last - first) * (second - start) / (end - start)
    return path[0][1] if second < path[0][0] else path[-1][1]


class ReframeTest(unittest.TestCase):
    def test_a_walking_person_stays_in_the_safe_part_of_the_window(self) -> None:
        seen = walking()
        path = camera_path(seen, WINDOW)
        self.assertLessEqual(len(path), MAX_FOLLOW_POINTS)
        for at, x, _ in seen:
            self.assertLess(abs(camera_at(path, at) - x), WINDOW * (0.5 - SAFE_MARGIN / PHONE[0]))

    def test_the_camera_does_not_fall_behind_a_person_who_speeds_up(self) -> None:
        seen = [(step / 4, 700 - step * step * 8.0, 500.0) for step in range(9)]
        path = camera_path(seen, WINDOW)
        reach = WINDOW * (FOLLOW_DEAD_ZONE + FOLLOW_TOLERANCE) + 1
        for at, x, _ in seen:
            self.assertLessEqual(abs(camera_at(path, at) - x), reach)

    def test_small_movements_do_not_move_the_camera(self) -> None:
        seen = [(step / 4, 900 + step % 3 * 15, 500) for step in range(20)]
        path = camera_path(seen, WINDOW)
        self.assertEqual({x for _, x, _ in path}, {900})

    def test_two_people_need_a_choice(self) -> None:
        found = [(0.0, [(400.0, 500.0), (1500.0, 500.0)]), (0.25, [(1490.0, 500.0)]), (0.5, [(420.0, 500.0)])]
        with self.assertRaises(TwoPeopleError):
            subject(found, 1920)
        self.assertEqual([x for _, x, _ in subject(found, 1920, "left")], [400, 420])
        self.assertEqual([x for _, x, _ in subject(found, 1920, "right")], [1500, 1490])

    def test_no_face_is_an_error(self) -> None:
        with self.assertRaises(ValueError):
            subject([(0.0, [])], 1920)

    def test_a_missing_package_is_named(self) -> None:
        with (
            mock.patch("importlib.import_module", side_effect=ImportError),
            self.assertRaisesRegex(RuntimeError, "opencv-python-headless"),
        ):
            face_detector()

    def test_the_saved_path_is_read_and_checked(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "reframe.json"
            file.write_text(json.dumps({"clips": {"a.mp4": [[0, 100, 5], [2, 900, 5]]}}), encoding="utf-8")
            self.assertEqual([point.x for point in saved_path(file, "a.mp4")], [100, 900])
            with self.assertRaisesRegex(ValueError, "no path for the clip"):
                saved_path(file, "b.mp4")
            file.write_text(json.dumps({"clips": {"a.mp4": [[2, 1, 1], [1, 1, 1]]}}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "must grow"):
                saved_path(file, "a.mp4")

    def test_the_camera_moves_evenly_between_the_points_of_a_path(self) -> None:
        points = points_of([[0, 300, 500, 1], [4, 1600, 500, 1]])
        path = keys(points, SCREEN, PHONE, Speed(), 0, 5, follow=True)
        self.assertEqual(path[1].move, 4)
        (found,) = window_filters(path, 30, follow=True)
        self.assertNotIn("(3-2*", found)

    def test_the_fit_follow_and_the_path_go_together(self) -> None:
        Clip(file="a.mp4", fit="follow", reframe="r.json")
        with self.assertRaises(ValueError):
            Clip(file="a.mp4", fit="follow")
        with self.assertRaises(ValueError):
            Clip(file="a.mp4", reframe="r.json")

    def test_the_film_gets_the_fit_and_the_path(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            film = root / "film.json"
            film.write_text(json.dumps({"scenes": [{"clip": {"file": "a.mp4"}}, {}]}), encoding="utf-8")
            self.assertEqual(use_path(film, root / "a.mp4", root / "data" / "reframe.json", root), 1)
            clip = json.loads(film.read_text(encoding="utf-8"))["scenes"][0]["clip"]
            self.assertEqual((clip["fit"], clip["reframe"]), ("follow", "data/reframe.json"))


if __name__ == "__main__":
    unittest.main()
