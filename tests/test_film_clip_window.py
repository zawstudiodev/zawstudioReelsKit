import unittest
from typing import Any

from reelskit.delivery.profiles import Zones
from reelskit.film.clip_layout import Change, Place, SlotLayout
from reelskit.film.clip_window import SlotView, slot_views
from support import pictures

FRAME = (1080, 1920)
ZONES = Zones(top=288, bottom=672)


def views(*places: Place, first: int = 0, fps: int = 30, **fields: Any) -> list[SlotView]:
    layout = SlotLayout(places=places, **fields)
    stages = layout.arranged(len(places), first / fps, FRAME, ZONES)
    return slot_views(layout, stages, FRAME, first, fps)


def moved(place: Place, *, start: float = 0.5, move_s: float = 0.5, **fields: Any) -> dict[str, Any]:
    return {"changes": (Change(places=(place,), start=start, move_s=move_s),)} | fields


def white(rows: list[bytes]) -> tuple[int, int, int, int]:
    """Return x, y, width and height of the white rectangle in a mask."""
    lines = [number for number, row in enumerate(rows) if b"\xff" in row]
    widest = max(rows, key=lambda row: row.count(b"\xff"))
    return widest.index(b"\xff"), lines[0], widest.count(b"\xff"), len(lines)


class MaskTests(unittest.TestCase):
    def test_plain_slot_that_stands_still_needs_no_mask(self) -> None:
        view = views(Place(0, 300, 1080, 400))[0]
        self.assertEqual((view.masks(0), view.outline), ({}, (0, 300, 1080, 400)))
        self.assertNotIn("movie=", view.filters((0.5, 0.5), 30, 0))

    def test_round_corners_are_smooth(self) -> None:
        masks = views(Place(100, 300, 120, 100), radius=20)[0].masks(4)
        self.assertEqual(list(masks), ["slot4.png"])
        rows = pictures(masks["slot4.png"])[0]
        self.assertEqual((len(rows), len(rows[0])), (100, 120))
        self.assertEqual((rows[0][0], rows[0][60], rows[50][0]), (0, 255, 255))
        self.assertTrue(set(rows[2]) - {0, 255})
        self.assertEqual(rows, rows[::-1])
        self.assertEqual(rows, [row[::-1] for row in rows])
        inside = sum(map(sum, rows)) / 255
        self.assertAlmostEqual(inside, 120 * 100 - (4 - 3.14159) * 20 * 20, delta=5)

    def test_radius_is_at_most_half_of_a_side(self) -> None:
        rows = pictures(views(Place(0, 300, 100, 100), radius=900)[0].masks(0)["slot0.png"])[0]
        self.assertAlmostEqual(sum(map(sum, rows)) / 255, 3.14159 * 50 * 50, delta=10)

    def test_border_is_cut_from_the_inside(self) -> None:
        masks = views(Place(0, 300, 200, 100), border=10)[0].masks(0)
        self.assertEqual(list(masks), ["inside0.png"])
        self.assertEqual(white(pictures(masks["inside0.png"])[0]), (10, 10, 180, 80))

    def test_moving_slot_has_a_mask_for_every_frame_of_its_way(self) -> None:
        view = views(Place(0, 0, 200, 100), **moved(Place(800, 1000, 100, 200)))[0]
        self.assertEqual(view.outline, (0, 0, 900, 1200))
        shapes = [white(rows) for rows in pictures(view.masks(0)["slot0.png"])]
        self.assertEqual(len(shapes), 1 + 15)
        self.assertEqual((shapes[0], shapes[-1]), ((0, 0, 200, 100), (800, 1000, 100, 200)))
        self.assertEqual(sorted(shapes), shapes)

    def test_slot_that_leaves_the_frame_is_cut_at_its_edge(self) -> None:
        change = Change(places=(Place(0, 300, 200, 200),), start=0.5, move_s=0.1)
        below = views(Place(0, 300, 200, 200), Place(200, 1700, 200, 220), changes=(change,))[1]
        self.assertEqual(below.outline, (200, 1700, 200, 220))
        masks = pictures(below.masks(0)["slot0.png"])
        self.assertEqual([white(rows)[3] for rows in masks[:3]], [220, 163, 57])
        self.assertFalse(any(map(any, masks[-1])))

    def test_slot_as_large_as_the_frame_has_no_corners_and_no_border(self) -> None:
        small = Place(100, 300, 400, 400)
        view = views(Place(0, 0, *FRAME), **moved(small, radius=40, border=8))[0]
        first, *_, last = pictures(view.masks(0)["inside0.png"])
        self.assertEqual((white(first), white(last)), ((0, 0, *FRAME), (108, 308, 384, 384)))
        self.assertEqual((first[0][0], last[308][108]), (255, 0))


class ShadowTests(unittest.TestCase):
    def test_shadow_gets_room_around_the_slot(self) -> None:
        view = views(Place(100, 300, 400, 300), shadow=40)[0]
        self.assertEqual(view.outline, (40, 240, 520, 420))
        self.assertEqual(white(pictures(view.masks(0)["slot0.png"])[0]), (60, 60, 400, 300))
        self.assertEqual(views(Place(0, 300, 1080, 300), shadow=40)[0].outline, (0, 240, 1080, 420))

    def test_shadow_is_the_blurred_mask_below_the_slot(self) -> None:
        filters = views(Place(100, 300, 400, 300), shadow=40)[0].filters((0.5, 0.5), 30, 3)
        self.assertEqual(filters.count("movie=slot3.png"), 2)
        self.assertIn("gblur=sigma=20,lut=c0=val*0.5", filters)
        self.assertTrue(filters.endswith("[under3];[under3][cut3]overlay=shortest=1:format=rgb"))

    def test_slot_as_large_as_the_frame_has_no_shadow(self) -> None:
        view = views(Place(0, 0, *FRAME), shadow=40)[0]
        self.assertEqual((view.has_shadow, view.masks(0)), (False, {}))
        self.assertTrue(views(Place(0, 0, *FRAME), **moved(Place(100, 300, 400, 300), shadow=40))[0].has_shadow)


class TimeTests(unittest.TestCase):
    def frames(self, view: SlotView) -> list[tuple[int, int]]:
        return [white(rows)[:2] for rows in pictures(view.masks(0)["slot0.png"])]

    def test_move_counts_from_the_first_frame_of_its_scene(self) -> None:
        there = moved(Place(500, 0, 200, 200), start=2.5, move_s=0.1)
        view = views(Place(0, 0, 200, 200), first=60, **there)[0]
        self.assertIn("(t*30-15)/3", view.filters((0.5, 0.5), 30, 0))
        self.assertIn("settb=1/30,setpts='N+15*gte(N,1)'", view.filters((0.5, 0.5), 30, 0))

    def test_change_without_a_move_is_a_jump(self) -> None:
        view = views(Place(0, 0, 200, 200), **moved(Place(500, 0, 200, 200), move_s=0))[0]
        self.assertEqual(self.frames(view), [(0, 0), (500, 0)])
        filters = view.filters((0.5, 0.5), 30, 0)
        self.assertIn("(t*30-14)/1", filters)
        self.assertIn("settb=1/30,setpts='N+14*gte(N,1)'", filters)

    def test_slot_in_the_same_place_does_not_move(self) -> None:
        place = Place(0, 0, 200, 200)
        view = views(place, **moved(place))[0]
        self.assertEqual((view.is_moving, view.masks(0)), (False, {}))


class PictureTests(unittest.TestCase):
    def test_moving_picture_is_a_pixel_larger_than_its_mask(self) -> None:
        still = views(Place(0, 300, 200, 100))[0].filters((0.5, 0.5), 30, 0)
        self.assertIn("scale=w='max(round((200.000000))+0,", still)
        moving = views(Place(0, 300, 200, 100), **moved(Place(500, 300, 200, 100)))[0].filters((0.5, 0.5), 30, 0)
        self.assertIn("scale=w='max(round((200.000000))+2,", moving)

    def test_border_is_painted_below_the_picture(self) -> None:
        view = views(Place(0, 300, 200, 100), border=6, border_color="#FF3B30", radius=12)[0]
        filters = view.filters((0.5, 0.2), 30, 2)
        order = ["movie=inside2.png", "color=c=0xFF3B30:s=200x100:r=30", "movie=slot2.png"]
        places = [filters.index(part) for part in order]
        self.assertEqual(sorted(places), places)
        self.assertEqual(filters.count("alphamerge"), 2)

    def test_whole_picture_gives_its_shape_to_the_window(self) -> None:
        view = views(Place(0, 300, 1080, 400), radius=20)[0].fitted(16 / 9)
        self.assertEqual(view.outline, (184, 300, 711, 400))
