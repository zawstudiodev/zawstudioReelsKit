import json
import tempfile
import unittest
from pathlib import Path

from reelskit.film.scene import Clip
from reelskit.film.speed import Speed
from reelskit.film.window import Point, focus_points, keys, outside, points_of, window_at, window_filters
from reelskit.standards import FOCUS_MOVE_S, FOCUS_ZOOM, MAX_FOCUS_POINTS

SCREEN = (1920, 1080)
PHONE = (1080, 1920)


class WindowTest(unittest.TestCase):
    def test_points_come_from_lists_and_objects(self) -> None:
        found = points_of([[1, 10, 20], {"time": 2, "x": 30, "y": 40, "zoom": 3}])
        self.assertEqual(found, (Point(1, 10, 20, FOCUS_ZOOM), Point(2, 30, 40, 3)))

    def test_wrong_points_are_refused(self) -> None:
        for value in ([], 3, [[1, 2]], [[2, 0, 0], [1, 0, 0]], [[0, 0, 0, 0.5]], [[0, 0, True]], [{"x": 1}]):
            with self.subTest(value=value), self.assertRaises(ValueError):
                points_of(value)
        with self.assertRaises(ValueError):
            points_of([[at, 0, 0] for at in range(MAX_FOCUS_POINTS + 1)])

    def test_a_click_log_file_gives_the_points(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "clicks.json").write_text(json.dumps([{"time": 1, "x": 5, "y": 6}]), encoding="utf-8")
            (root / "bad.json").write_text("[", encoding="utf-8")
            self.assertEqual(focus_points("clicks.json", root), (Point(1, 5, 6),))
            for name in ("bad.json", "none.json"):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    focus_points(name, root)

    def test_the_window_has_the_shape_of_the_place_and_stays_on_the_picture(self) -> None:
        for x, y, zoom in ((0, 0, 1), (1920, 1080, 4), (960, 540, 2), (1919, 3, 1.5)):
            with self.subTest(x=x, y=y, zoom=zoom):
                window = window_at(Point(0, x, y, zoom), SCREEN, PHONE)
                self.assertGreaterEqual(min(window.left, window.top), 0)
                self.assertLessEqual(window.left + window.width, 1 + 1e-9)
                self.assertLessEqual(window.top + window.height, 1 + 1e-9)
                self.assertAlmostEqual(window.width * 1920 / (window.height * 1080), 1080 / 1920)

    def test_points_outside_the_picture_are_found(self) -> None:
        points = points_of([[0, 10, 10], [1, 2000, 10]])
        self.assertEqual(outside(points, SCREEN), [points[1]])

    def test_the_times_follow_the_start_and_the_speed_of_the_clip(self) -> None:
        points = points_of([[2, 0, 0], [2.2, 100, 100], [6, 500, 500]])
        path = keys(points, SCREEN, PHONE, Speed(((0, 2),)), 2, 5)
        self.assertEqual([round(key.at, 3) for key in path], [0, 0.1, 2])
        self.assertEqual([round(key.move, 3) for key in path], [FOCUS_MOVE_S, 0.1, FOCUS_MOVE_S])

    def test_the_filter_moves_only_what_changes(self) -> None:
        path = keys(points_of([[0, 100, 540], [3, 1800, 540]]), SCREEN, PHONE, Speed(), 0, 5)
        (found,) = window_filters(path, 30)
        self.assertIn("sense=source:eval=frame", found)
        self.assertIn("clip(((on/30)-2.4000)/0.6000,0,1)", found)
        self.assertIn("y0='H*(0.250000)'", found)

    def test_focus_needs_the_fit_cover(self) -> None:
        Clip(file="a.mp4", focus=[[0, 1, 1]])
        with self.assertRaises(ValueError):
            Clip(file="a.mp4", fit="contain", focus=[[0, 1, 1]])


if __name__ == "__main__":
    unittest.main()
