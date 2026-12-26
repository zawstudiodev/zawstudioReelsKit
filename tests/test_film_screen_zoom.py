import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from reelskit.film.clip_camera import Aim
from reelskit.film.clip_pointer import Spot
from reelskit.film.moves import Ease
from reelskit.film.screen_zoom import Clock, Mark, Point, Recording, ZoomFile, load
from reelskit.schema import SpecError
from reelskit.standards import MAX_ZOOM

FILE = "work/assets/video/screen.mp4"
CLOCK = Clock(from_s=2, fps=30)
SIZE = (1920, 1080)


def point(time: float, x: float = 0.2, y: float = 0.3, zoom: float = 2, move_s: float = 0.5) -> Point:
    return Point(time=time, x=x, y=y, zoom=zoom, move_s=move_s)


class CameraTests(unittest.TestCase):
    def test_camera_is_at_each_point_at_its_time_and_then_stays(self) -> None:
        camera = Recording(file=FILE, points=(point(4), point(6, x=0.8))).camera(CLOCK, 300)
        self.assertEqual(camera.first, Aim(0.2, 0.3, 1))
        self.assertEqual([(step.start, step.start + step.frames) for step in camera.steps], [(45, 60), (105, 120)])
        self.assertEqual([step.state for step in camera.steps], [Aim(0.2, 0.3, 2), Aim(0.8, 0.3, 2)])

    def test_scene_that_starts_later_begins_at_its_last_point(self) -> None:
        camera = Recording(file=FILE, points=(point(1), point(2), point(2.2), point(30))).camera(CLOCK, 60)
        self.assertEqual(camera.first, Aim(0.2, 0.3, 2))
        self.assertEqual([(step.start, step.frames) for step in camera.steps], [(0, 6)])

    def test_move_waits_for_the_one_before_it(self) -> None:
        camera = Recording(file=FILE, points=(point(4), point(4.2, move_s=2))).camera(CLOCK, 300)
        self.assertEqual([(step.start, step.frames) for step in camera.steps], [(45, 15), (60, 6)])

    def test_move_of_no_time_is_a_cut(self) -> None:
        step = Recording(file=FILE, points=(point(4, move_s=0),)).camera(CLOCK, 300).steps[0]
        self.assertGreater(step.start, 59)
        self.assertGreater(step.frames, 0)

    def test_recording_without_points_keeps_the_widest_view(self) -> None:
        camera = Recording(file=FILE, clicks=(Mark(3, 0.1, 0.1),)).camera(CLOCK, 300)
        self.assertEqual((camera.first, camera.steps), (Aim(0.5, 0.5, 1), ()))


class PointerTests(unittest.TestCase):
    def test_only_the_clicks_of_the_scene_get_a_ring(self) -> None:
        clicks = tuple(Mark(time, 0.5, 0.5) for time in (0, 1.4, 1.8, 2.51, 4, 9))
        pointer = Recording(file=FILE, clicks=clicks).pointer(SIZE, CLOCK, 60, "#FF0000", None)
        self.assertEqual([frame for frame, _ in pointer.clicks], [-6, 16])
        self.assertIsNone(pointer.way)

    def test_nothing_is_drawn_unless_the_clip_asks_for_it(self) -> None:
        marks = (Mark(3, 0.5, 0.5),)
        pointer = Recording(file=FILE, clicks=marks, cursor=marks).pointer(SIZE, CLOCK, 60, None, None)
        self.assertEqual((pointer.files(0), pointer.filters(0)), ({}, []))

    def test_cursor_goes_evenly_from_mark_to_mark(self) -> None:
        cursor = (Mark(1, 0, 0), Mark(3, 0.5, 0.5), Mark(5, 1, 0.5))
        pointer = Recording(file=FILE, cursor=cursor).pointer(SIZE, CLOCK, 60, None, 2)
        assert pointer.way is not None
        first, steps = pointer.way
        self.assertEqual(first, Spot(0, 0))
        self.assertEqual(
            [(step.start, step.frames, step.ease) for step in steps], [(-30, 60, Ease.EVEN), (30, 60, Ease.EVEN)]
        )
        self.assertEqual([step.state for step in steps], [Spot(0.5, 0.5), Spot(1, 0.5)])


class FileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "zoom.json"

    def load(self, **entry: Any) -> ZoomFile:
        self.path.write_text(json.dumps({"clips": [{"file": FILE} | entry]}), encoding="utf-8")
        return load(self.path)

    def test_missing_file_has_no_recordings(self) -> None:
        self.assertEqual(load(self.path), ZoomFile(()))

    def test_recording_is_found_by_its_file(self) -> None:
        found = self.load(points=[{"time": 1, "x": 0.2, "y": 0.3, "zoom": 2}]).recording(f"work/../{FILE}"[8:])
        self.assertEqual(found, Recording(file=FILE, points=(point(1, move_s=0.8),)))
        self.assertIsNone(self.load(clicks=[{"time": 1, "x": 0, "y": 1}]).recording("other.mp4"))

    def test_wrong_values_are_explained(self) -> None:
        good = {"time": 1, "x": 0.2, "y": 0.3, "zoom": 2}
        place = (
            "points item 1: x and y must be from 0 to 1, so divide pixels by the width and the height of the picture"
        )
        for entry, message in (
            ({}, "needs points, clicks or cursor"),
            ({"points": [good | {"x": 960}]}, place),
            ({"points": [good | {"time": -1}]}, "points item 1: time cannot be negative"),
            ({"points": [good | {"zoom": 0.5}]}, f"zoom must be from 1 (the widest view) to {MAX_ZOOM:g}"),
            ({"points": [good | {"zoom": MAX_ZOOM + 1}]}, f"zoom must be from 1 (the widest view) to {MAX_ZOOM:g}"),
            ({"points": [good | {"move_s": -1}]}, "move_s must be 0 (a cut) or more"),
            ({"points": [good, good]}, "the times of points must grow"),
            ({"clicks": [good]}, "clicks item 1: unknown fields: zoom"),
        ):
            with self.subTest(entry=entry), self.assertRaises(SpecError) as refused:
                self.load(**entry)
            self.assertIn(message, str(refused.exception))
            self.assertIn("zoom.json: clips item 1: ", str(refused.exception))

    def test_one_recording_has_one_entry(self) -> None:
        with self.assertRaisesRegex(ValueError, "^work/screen.mp4 has two entries, join them$"):
            ZoomFile(
                tuple(Recording(file=name, points=(point(1),)) for name in ("work/screen.mp4", "work//screen.mp4"))
            )
