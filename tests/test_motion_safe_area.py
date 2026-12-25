import unittest
from collections.abc import Callable
from typing import Any
from unittest import mock

from reelskit.delivery.profiles import PLATFORMS, Zones
from reelskit.motion import safe_area
from reelskit.motion.safe_area import MAX_MESSAGES, Moment, TextBox
from reelskit.motion.spec import MotionSpec
from reelskit.standards import OUTSIDE_LIMIT_S, OUTSIDE_STEP_S, OUTSIDE_TOLERANCE, SAFE_MARGIN, VISIBLE_OPACITY

ZONES = PLATFORMS["all"].zones

type Show = Callable[[float], list[TextBox]]


def text_box(element: str = "/0", **changes: Any) -> TextBox:
    place: dict[str, Any] = {"text": "Order today", "left": 200, "top": 500, "right": 800, "bottom": 600}
    return TextBox(element, **(place | changes))


def always(**changes: Any) -> Show:
    return lambda _: [text_box(**changes)]


def outside(count: int) -> Show:
    """Return this many texts at the left edge of the frame."""
    boxes = [text_box(f"/{number}", left=0) for number in range(count)]
    return lambda _: boxes


def between(start: float, end: float, **changes: Any) -> Show:
    """Return a text that changes only for a part of the film."""
    return lambda time: [text_box(**changes if start <= time < end else {})]


def problems(show: Show, zones: Zones = ZONES) -> list[str]:
    """Check a film of three seconds with the boxes that the function gives for each moment."""
    times = [round(index * OUTSIDE_STEP_S, 3) for index in range(round(3 / OUTSIDE_STEP_S))]
    return safe_area.problems([Moment(time, tuple(show(time))) for time in times], zones)


class LastingTextTests(unittest.TestCase):
    def test_every_stay_of_half_a_second_is_found(self) -> None:
        for start in (1, 1.01, 1.05, 1.09, 1.1, 2.5):
            with self.subTest(start=start):
                found = problems(between(start, start + 0.5, left=106))
                self.assertEqual(len(found), 1)
                self.assertIn('"Order today" leaves the safe area by 24 px at ', found[0])

    def test_shorter_stay_is_part_of_the_animation(self) -> None:
        self.assertEqual(problems(between(1, 1.4, left=20)), [])

    def test_two_short_stays_do_not_add_up(self) -> None:
        for pause in ([text_box()], []):

            def show(time: float, pause: list[TextBox] = pause) -> list[TextBox]:
                return pause if 0.4 <= time < 0.6 or time >= 1 else [text_box(left=20)]

            with self.subTest(pause=pause):
                self.assertEqual(problems(show), [])

    def test_flight_does_not_change_the_reported_distance(self) -> None:
        def left(time: float) -> float:
            return -400 if time < 0.3 or time > 2.5 else 106

        message = (
            '"Order today" leaves the safe area by 24 px at 0.3 s: its left edge is at 106 px, the limit is 130 px'
        )
        self.assertEqual(problems(lambda time: [text_box(left=left(time))]), [message])

    def test_worst_lasting_distance_and_its_moment_are_reported(self) -> None:
        found = problems(lambda time: [text_box(right=950 + time * 20)])
        self.assertEqual(len(found), 1)
        self.assertIn("by 50 px at 2.5 s: its right edge is at 1000 px, the limit is 950 px", found[0])

    def test_small_rounding_of_a_text_width_is_allowed(self) -> None:
        for distance, count in ((OUTSIDE_TOLERANCE, 0), (OUTSIDE_TOLERANCE + 1, 1)):
            with self.subTest(distance=distance):
                self.assertEqual(len(problems(always(right=950 + distance))), count)


class SideTests(unittest.TestCase):
    def test_every_side_has_its_own_limit(self) -> None:
        for change, expected in (
            ({"left": 100}, "by 30 px at 0 s: its left edge is at 100 px, the limit is 130 px"),
            ({"right": 980}, "by 30 px at 0 s: its right edge is at 980 px, the limit is 950 px"),
            ({"top": 250}, "by 38 px at 0 s: its top edge is at 250 px, the limit is 288 px"),
            ({"bottom": 1300}, "by 52 px at 0 s: its bottom edge is at 1300 px, the limit is 1248 px"),
        ):
            with self.subTest(change):
                self.assertEqual(problems(always(**change)), [f'"Order today" leaves the safe area {expected}'])

    def test_covered_zones_come_from_the_platform(self) -> None:
        for name, count in (("all", 1), ("youtube", 1), ("instagram", 0), ("tiktok", 0)):
            with self.subTest(name):
                self.assertEqual(len(problems(always(top=270), PLATFORMS[name].zones)), count)

    def test_text_that_fills_the_safe_area_is_fine(self) -> None:
        self.assertEqual(problems(always(left=130, top=288, right=950, bottom=1248)), [])


class MessageTests(unittest.TestCase):
    def test_each_text_gives_one_message_in_the_order_of_the_film(self) -> None:
        def show(time: float) -> list[TextBox]:
            late = [text_box("/1", text="Late", left=100, right=990)] if time >= 1 else []
            return [*late, text_box("/2", text="Early", left=100)] if time < 2 else late

        starts = [message.split(" by ")[0] for message in problems(show)]
        self.assertEqual(starts, ['"Early" leaves the safe area', '"Late" leaves the safe area'])

    def test_many_texts_are_summed_up(self) -> None:
        for count, last in (
            (MAX_MESSAGES, '"Order today" leaves'),
            (MAX_MESSAGES + 3, "3 more texts leave the safe area"),
        ):
            with self.subTest(count=count):
                found = problems(outside(count))
                self.assertEqual(len(found), min(count, MAX_MESSAGES + 1))
                self.assertTrue(found[-1].startswith(last), found[-1])

    def test_long_text_is_shortened(self) -> None:
        found = problems(always(text="Zażółć gęślą jaźń, " * 5, left=0))
        self.assertTrue(found[0].startswith('"Zażółć gęślą jaźń, Zażółć gęślą jaźń, Za..." leaves'), found[0])


class LookTests(unittest.TestCase):
    def test_whole_film_is_read_in_steps(self) -> None:
        camera = mock.Mock()
        camera.ask.return_value = [{"element": "/0", "text": "A", "left": 1, "top": 2, "right": 3, "bottom": 4}]
        moments = safe_area.look(MotionSpec("page.html", 3.05), camera)
        times = [moment.time for moment in moments]
        self.assertEqual((times[:3], times[-1], len(times)), ([0, 0.1, 0.2], 3, 31))
        self.assertEqual(moments[1], Moment(0.1, (TextBox("/0", "A", 1, 2, 3, 4),)))
        time, script, opacity = camera.ask.call_args.args
        self.assertEqual((time, opacity), (3, VISIBLE_OPACITY))
        self.assertIn("getClientRects", script)

    def test_steps_are_close_enough_for_the_time_limit(self) -> None:
        self.assertEqual((OUTSIDE_LIMIT_S, OUTSIDE_STEP_S), (0.5, 0.1))
        self.assertAlmostEqual(OUTSIDE_LIMIT_S / OUTSIDE_STEP_S, round(OUTSIDE_LIMIT_S / OUTSIDE_STEP_S))

    def test_tolerance_and_opacity_stay_below_what_a_viewer_notices(self) -> None:
        self.assertEqual((OUTSIDE_TOLERANCE, SAFE_MARGIN), (4, 130))
        self.assertGreater(VISIBLE_OPACITY, 0.05)
        self.assertLessEqual(VISIBLE_OPACITY, 0.1)


if __name__ == "__main__":
    unittest.main()
