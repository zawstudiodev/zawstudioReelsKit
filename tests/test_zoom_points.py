import json
import tempfile
import unittest
from pathlib import Path

from reelskit.film.clip_layout import Window
from reelskit.film.screen_zoom import Mark, Point, Recording, load
from reelskit.project import zoom_points
from reelskit.project.click_log import ClickLog
from support import SCREEN, film_spec, touch

FRAME = Window(0, 0, 1080, 1920, 768)
WINDOW = Window(80, 480, 920, 518, 739)
SHAPE = 16 / 9


def clicks(*places: tuple[float, float, float]) -> list[Mark]:
    return [Mark(*place) for place in places]


class ZoomTests(unittest.TestCase):
    def test_usual_text_of_a_screen_becomes_readable(self) -> None:
        for windows, shape, zoom in (
            ([FRAME], SHAPE, 1.2),
            ([WINDOW], SHAPE, 3),
            ([FRAME, WINDOW], SHAPE, 3),
            ([Window(0, 0, 1080, 960, 480)], SHAPE, 2.4),
            ([Window(0, 0, 2160, 3840, 1536)], SHAPE, 1),
        ):
            with self.subTest(windows=windows):
                self.assertEqual(zoom_points.readable_zoom(windows, shape), zoom)

    def test_every_place_of_a_recording_counts(self) -> None:
        zoomed, change = {"file": SCREEN, "fit": "zoom"}, {"start": 1, "name": "side-by-side"}
        layout = {"name": "top-bottom", "slots": [{"file": "face.mp4"}, zoomed], "changes": [change]}
        spec = film_spec(scenes=[{"start": 0, "end": 2, "clip": zoomed}, {"start": 0, "end": 2, "layout": layout}])
        found = zoom_points.zoomed_clips(spec)
        self.assertEqual(list(found), [SCREEN])
        self.assertEqual(
            [(window.x, window.y, window.w) for window in found[SCREEN]],
            [(0, 0, 1080), (0, 776, 1080), (548, 288, 532)],
        )
        self.assertEqual(zoom_points.zoomed_clips(film_spec()), {})


class PointTests(unittest.TestCase):
    def times(self, *places: tuple[float, float, float], zoom: float = 2, shape: float = SHAPE) -> list[float]:
        return [point.time for point in zoom_points.points(clicks(*places), [FRAME], shape, zoom)]

    def test_camera_arrives_before_the_click(self) -> None:
        found = zoom_points.points(clicks((2, 0.12345, 0.5)), [FRAME], SHAPE, 1.5)
        self.assertEqual(found, (Point(time=1.7, x=0.1235, y=0.5, zoom=1.5),))

    def test_camera_stays_while_the_clicks_are_well_in_the_view(self) -> None:
        self.assertEqual(self.times((2, 0.5, 0.5), (3, 0.55, 0.6), (4, 0.45, 0.4), (5, 0.62, 0.5)), [1.7, 4.7])

    def test_camera_does_not_move_when_it_cannot_come_nearer(self) -> None:
        self.assertEqual(self.times((2, 0.01, 0.01), (3, 0, 0)), [1.7])

    def test_quick_clicks_leave_time_to_see_each_place(self) -> None:
        self.assertEqual(self.times((0.1, 0.1, 0.5), (0.2, 0.9, 0.5), (2, 0.1, 0.5)), [0, 0.5, 1.7])

    def test_every_window_must_show_the_click(self) -> None:
        near = clicks((2, 0.5, 0.5), (3, 0.62, 0.5))
        self.assertEqual(len(zoom_points.points(near, [WINDOW], SHAPE, 2)), 1)
        self.assertEqual(len(zoom_points.points(near, [WINDOW, FRAME], SHAPE, 2)), 2)


class RecordingTests(unittest.TestCase):
    def test_cursor_keeps_only_the_marks_that_change_its_way(self) -> None:
        straight = [(index / 10, index / 20, 0.2 + 0.001 * (index % 2)) for index in range(11)]
        cursor = tuple(clicks(*straight, (1.1, 0.5, 0.9), (1.2, 0.5, 0.9)))
        log = ClickLog((Mark(0.5, 0.123456, 0.5), Mark(9, 0.5, 0.5)), (*cursor, Mark(9, 0, 0)))
        found = zoom_points.recording(SCREEN, log, [FRAME], SHAPE, 5, 2)
        self.assertEqual([mark.time for mark in found.cursor], [0, 1, 1.1, 1.2])
        self.assertEqual(found.clicks, (Mark(0.5, 0.1235, 0.5),))
        self.assertEqual([(point.time, point.zoom) for point in found.points], [(0.2, 2)])

    def test_zoom_is_chosen_when_none_is_given(self) -> None:
        log = ClickLog((Mark(1, 0.5, 0.5),), ())
        found = zoom_points.recording(SCREEN, log, [FRAME], SHAPE, 5, None)
        self.assertEqual((found.points[0].zoom, found.cursor), (1.2, ()))


class SaveTests(unittest.TestCase):
    def setUp(self) -> None:
        self.project = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = zoom_points.path_of(self.project)
        self.path.parent.mkdir()

    def recording(self, file: str, time: float) -> Recording:
        return Recording(file=file, points=(Point(time=time, x=0.5, y=0.5, zoom=2),), clicks=(Mark(time, 0.5, 0.5),))

    def test_points_of_other_clips_stay(self) -> None:
        first, second = self.recording("work/żółw.mp4", 1), self.recording(SCREEN, 2)
        zoom_points.save(self.project, [first, second])
        zoom_points.save(self.project, [self.recording(f"./{SCREEN}", 3)])
        self.assertEqual(load(self.path).clips, (first, self.recording(f"./{SCREEN}", 3)))
        self.assertEqual([file.name for file in self.path.parent.iterdir()], ["zoom.json"])

    def test_every_mark_has_a_line_of_its_own(self) -> None:
        zoom_points.save(self.project, [self.recording("żółw.mp4", 1)])
        text = self.path.read_text(encoding="utf-8")
        self.assertIn('\n        {"time": 1, "x": 0.5, "y": 0.5, "zoom": 2, "move_s": 0.8}\n', text)
        self.assertIn('"file": "żółw.mp4"', text)
        self.assertEqual(json.loads(text)["clips"][0]["cursor"], [])

    def test_damaged_file_is_not_replaced(self) -> None:
        touch(self.path, b'{"clips": [')
        with self.assertRaisesRegex(ValueError, r"zoom\.json"):
            zoom_points.save(self.project, [self.recording(SCREEN, 1)])
        self.assertEqual(self.path.read_bytes(), b'{"clips": [')
