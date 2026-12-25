import re
import unittest
from itertools import pairwise
from typing import Any

from reelskit.delivery.profiles import PLATFORMS, Zones
from reelskit.film.clip_layout import CORNERS, LAYOUTS, Change, Place, SlotLayout, Stage, Window, place_problems
from reelskit.standards import LAYOUT_SIZE, MIN_SLOT_SIDE, SAFE_MARGIN

ZONES = Zones(top=288, bottom=672)
FREE = range(ZONES.top, LAYOUT_SIZE[1] - ZONES.bottom + 1)
Box = tuple[int, int, int, int]


def box(window: Window) -> Box:
    return window.x, window.y, window.w, window.h


def stages(count: int = 2, zones: Zones = ZONES, **fields: Any) -> tuple[Stage, ...]:
    return SlotLayout(**fields).arranged(count, 0, LAYOUT_SIZE, zones)


def boxes(count: int = 2, zones: Zones = ZONES, **fields: Any) -> list[Box]:
    return [box(window) for window in stages(count, zones, **fields)[0].windows]


class NamedLayoutTests(unittest.TestCase):
    def test_every_layout_has_its_own_places(self) -> None:
        for name, expected in (
            ("top-bottom", [(0, 288, 1080, 472), (0, 776, 1080, 472)]),
            ("side-by-side", [(0, 288, 532, 960), (548, 288, 532, 960)]),
            ("three-rows", [(0, 288, 1080, 309), (0, 613, 1080, 310), (0, 939, 1080, 309)]),
            ("picture-in-picture", [(0, 0, 1080, 1920), (560, 288, 390, 520)]),
            ("window", [(0, 288, 1080, 960)]),
        ):
            with self.subTest(name):
                self.assertEqual(boxes(LAYOUTS[name], name=name), expected)

    def test_slots_stay_in_the_uncovered_part_of_every_platform(self) -> None:
        for platform in PLATFORMS.values():
            zones = platform.zones
            for name in ("top-bottom", "side-by-side", "three-rows"):
                with self.subTest(platform=platform.name, layout=name):
                    shown = boxes(LAYOUTS[name], zones, name=name)
                    self.assertEqual(min(y for _, y, _, _ in shown), zones.top)
                    self.assertEqual(max(y + h for _, y, _, h in shown), 1920 - zones.bottom)

    def test_gap_and_margin_leave_space(self) -> None:
        upper, lower = boxes(name="top-bottom", gap=40, margin=30)
        self.assertEqual((upper, lower), ((30, 318, 1020, 430), (30, 788, 1020, 430)))
        self.assertEqual(lower[1] - upper[1] - upper[3], 40)

    def test_slots_can_reach_the_edges_of_the_frame(self) -> None:
        for name, expected in (
            ("top-bottom", [(0, 0, 1080, 760), (0, 776, 1080, 1144)]),
            ("side-by-side", [(0, 0, 532, 1920), (548, 0, 532, 1920)]),
            ("three-rows", [(0, 0, 1080, 597), (0, 613, 1080, 310), (0, 939, 1080, 981)]),
        ):
            with self.subTest(name):
                self.assertEqual(boxes(LAYOUTS[name], name=name, area="frame"), expected)

    def test_small_window_stands_in_a_corner_of_the_safe_area(self) -> None:
        for corner, place in zip(CORNERS, ((130, 288), (560, 288), (130, 728), (560, 728)), strict=True):
            with self.subTest(corner):
                window = boxes(name="picture-in-picture", corner=corner)[1]
                self.assertEqual(window[:2], place)
        inside = boxes(name="picture-in-picture", corner="bottom-left", margin=SAFE_MARGIN + 20)[1]
        self.assertEqual(inside[:2], (150, 578))

    def test_free_places_are_taken_as_they_are(self) -> None:
        places = (Place(0, 0, 700, 900), Place(300, 800, 700, 900))
        self.assertEqual(boxes(places=places), [(0, 0, 700, 900), (300, 800, 700, 900)])


class AimTests(unittest.TestCase):
    def test_focus_goes_to_the_middle_of_the_uncovered_part(self) -> None:
        for place, aim in (
            (Place(0, 0, 1080, 1920), 768),
            (Place(0, 400, 1080, 400), 600),
            (Place(0, 0, 1080, 760), 524),
            (Place(0, 1300, 1080, 600), 1600),
        ):
            with self.subTest(place):
                self.assertEqual(stages(1, places=(place,))[0].windows[0].aim, aim)

    def test_focus_stops_where_the_picture_would_end(self) -> None:
        window = Window(0, 0, 1080, 1920, aim=768)
        for ratio, share, height in ((9 / 16, 0.3, 576), (9 / 16, 0.9, 1728), (0.5, 0.5, 840), (0.5, 0.4, 768)):
            with self.subTest(ratio=ratio, share=share):
                self.assertEqual(window.focus_height(ratio, share), height)

    def test_whole_picture_stays_near_the_aim(self) -> None:
        for window, ratio, expected in (
            (Window(0, 0, 1080, 1920, 768), 16 / 9, (0, 464, 1080, 608)),
            (Window(0, 0, 1080, 1920, 200), 1, (0, 0, 1080, 1080)),
            (Window(100, 300, 800, 400, 500), 0.5, (400, 300, 200, 400)),
        ):
            with self.subTest(expected):
                self.assertEqual(box(window.fitted(ratio)), expected)


class ChangeTests(unittest.TestCase):
    def test_slot_that_a_layout_does_not_show_waits_below_the_frame(self) -> None:
        change = Change(start=2, name="top-bottom")
        first, second = (stage.windows[2] for stage in stages(3, name="three-rows", changes=(change,)))
        self.assertEqual((box(first), box(second)), ((0, 939, 1080, 309), (0, 1920, 1080, 309)))
        self.assertEqual(second.aim - second.y, first.aim - first.y)
        later = Change(start=2, name="three-rows")
        before, after = (stage.windows[2] for stage in stages(3, name="top-bottom", changes=(later,)))
        self.assertEqual((before.y, box(after)), (1920, (0, 939, 1080, 309)))

    def test_waiting_slot_hides_its_shadow_too(self) -> None:
        change = Change(start=2, name="top-bottom")
        self.assertEqual(stages(3, name="three-rows", changes=(change,), shadow=40)[1].windows[2].y, 1960)

    def test_changes_follow_each_other_in_the_scene(self) -> None:
        def check(*times: tuple[float, float]) -> None:
            changes = tuple(Change(start=start, move_s=move_s, name="top-bottom") for start, move_s in times)
            SlotLayout(name="side-by-side", changes=changes).check_times(1, 5)

        check((1, 0.5), (1.5, 0), (1.5, 3.5))
        check((4.7, 0.3))
        for number, times, ready in (
            (1, [(0.9, 0.5)], "1"),
            (1, [(5, 0)], "1"),
            (1, [(4.7, 0.5)], "1"),
            (2, [(2, 1), (2.5, 0.1)], "3"),
        ):
            with (
                self.subTest(times),
                self.assertRaisesRegex(ValueError, f"^change {number} .+ from {ready} to 5 s, in the time"),
            ):
                check(*times)

    def test_places_keep_their_gaps_in_another_size(self) -> None:
        for factor in (2 / 3, 2):
            grown = stages(3, name="three-rows")[0].grown(factor).windows
            gaps = [after.y - before.y - before.h for before, after in pairwise(grown)]
            with self.subTest(factor):
                self.assertLessEqual(max(gaps) - min(gaps), 1)
                self.assertEqual(grown[-1].y + grown[-1].h, round(1248 * factor))


class ProblemTests(unittest.TestCase):
    def test_wrong_fields_are_explained(self) -> None:
        names = ", ".join(LAYOUTS)
        place = (Place(0, 0, 500, 500),)
        for message, fields in (
            (f"a layout needs either places or a name, one of: {names}", {}),
            (f"a layout needs either places or a name, one of: {names}", {"name": "top-bottom", "places": place}),
            (f"unknown layout 'grid', use one of: {names}", {"name": "grid"}),
            ("corner: not used with top-bottom", {"name": "top-bottom", "corner": "top-left"}),
            ("area: not used with picture-in-picture", {"name": "picture-in-picture", "area": "frame"}),
            ("area: not used with places", {"places": place, "area": "frame"}),
            (
                f"unknown corner 'left', use one of: {', '.join(CORNERS)}",
                {"name": "picture-in-picture", "corner": "left"},
            ),
            ("unknown area 'all', use one of: visible, frame", {"name": "top-bottom", "area": "all"}),
            ("the number of slots is 2, the layout needs 3", {"name": "three-rows"}),
            ("gap, margin, radius, border and shadow cannot be negative", {"name": "top-bottom", "gap": -1}),
            ("gap, margin, radius, border and shadow cannot be negative", {"name": "top-bottom", "shadow": -1}),
            ("y: not used in a layout, use places for free positions", {"name": "top-bottom", "y": 640}),
        ):
            with self.subTest(message), self.assertRaisesRegex(ValueError, f"^{re.escape(message)}$"):
                SlotLayout(**fields).check_layout(2)
        with self.assertRaisesRegex(ValueError, "^move_s cannot be negative$"):
            Change(start=1, move_s=-0.1, name="top-bottom")

    def test_layout_with_the_most_slots_decides(self) -> None:
        layout = SlotLayout(name="top-bottom", changes=(Change(start=1, name="three-rows"),))
        layout.check_layout(3)
        with self.assertRaisesRegex(ValueError, "the number of slots is 2, the layout needs 3"):
            layout.check_layout(2)

    def test_place_must_be_large_enough_and_in_the_frame(self) -> None:
        for place, problem in (
            (Place(0, 0, 1080, 1920), None),
            (Place(980, 0, MIN_SLOT_SIDE, MIN_SLOT_SIDE), None),
            (Place(0, 0, MIN_SLOT_SIDE - 1, 500), "each side must be at least 100 px"),
            (Place(-1, 0, 500, 500), "it leaves the frame of 1080 x 1920 px"),
            (Place(600, 0, 500, 500), "it leaves the frame of 1080 x 1920 px"),
            (Place(0, 1500, 500, 500), "it leaves the frame of 1080 x 1920 px"),
            (Place(0, 5000, 500, 500), "it leaves the frame of 1080 x 1920 px"),
        ):
            with self.subTest(place):
                found = place_problems(stages(1, places=(place,)), LAYOUT_SIZE)
                named = f"slot 1 is {place.w} x {place.h} px at x {place.x} and y {place.y}, {problem}"
                self.assertEqual(found, [named] if problem else [])

    def test_waiting_slot_is_no_problem_and_a_repeated_one_is_named_once(self) -> None:
        for shadow in (0, 20):
            waiting = stages(3, name="three-rows", shadow=shadow, changes=(Change(start=1, name="top-bottom"),))
            self.assertEqual(waiting[1].windows[2].y, 1920 + shadow)
            self.assertEqual(place_problems(waiting, LAYOUT_SIZE, shadow), [])
        changes = (Change(start=1, name="top-bottom", area="frame"),)
        self.assertEqual(len(place_problems(stages(name="top-bottom", gap=900, changes=changes), LAYOUT_SIZE)), 2)
