import unittest

from reelskit.film.clip_layout import Window
from reelskit.film.screen_zoom import Mark, Point
from reelskit.project import zoom_points
from reelskit.project.click_log import ClickLog
from support import SCREEN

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
