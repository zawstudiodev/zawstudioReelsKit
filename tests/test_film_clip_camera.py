import unittest
from itertools import product

from reelskit.delivery.profiles import Zones
from reelskit.film.clip_camera import Aim, Camera, filling, shown_height, visible
from reelskit.film.clip_layout import Change, Place, SlotLayout, Window
from reelskit.film.clip_window import SlotView, slot_views
from reelskit.film.moves import Step

FRAME = (1080, 1920)
SCREEN = 16 / 9
WHOLE = Window(0, 0, 1080, 1920, 768)


def view(*places: Place) -> SlotView:
    changes = tuple(Change(places=(place,), start=index, move_s=0.5) for index, place in enumerate(places[1:], start=1))
    layout = SlotLayout(places=places[:1], changes=changes)
    return slot_views(layout, layout.arranged(1, 0, FRAME, Zones(top=288, bottom=672)), FRAME, 0, 30)[0]


class VisibleTests(unittest.TestCase):
    def test_view_never_leaves_the_picture(self) -> None:
        windows = (WHOLE, Window(80, 300, 920, 900, 700), Window(0, 1000, 1080, 400, 1100))
        places = (0, 0.02, 0.5, 0.97, 1)
        for window, x, y, zoom, shape in product(windows, places, places, (1, 1.3, 10), (SCREEN, 1, 9 / 16, 4)):
            left, top, size = visible(Aim(x, y, zoom), window, shape)
            wide, high = filling(window, shape)
            with self.subTest(window=window, x=x, y=y, zoom=zoom, shape=shape):
                self.assertGreaterEqual(min(left, top), 0)
                self.assertLessEqual(max(left + wide * size, top + high * size), 1.000001)

    def test_view_has_the_shape_of_the_window(self) -> None:
        for window, shape in ((WHOLE, SCREEN), (Window(0, 300, 1080, 400, 500), SCREEN), (WHOLE, 0.3)):
            wide, high = filling(window, shape)
            self.assertAlmostEqual(wide / high * shape, window.w / window.h)
            self.assertEqual(max(wide, high), 1)

    def test_point_is_at_the_aim_of_the_window(self) -> None:
        left, top, size = visible(Aim(0.5, 0.5, 2), WHOLE, SCREEN)
        self.assertAlmostEqual(left + filling(WHOLE, SCREEN)[0] * size / 2, 0.5)
        self.assertAlmostEqual(top + 768 / 1920 * size, 0.5)
        self.assertEqual(shown_height(Aim(0.5, 0.5, 2), WHOLE, SCREEN), 768)

    def test_point_near_an_edge_comes_as_near_as_it_can(self) -> None:
        self.assertEqual(shown_height(Aim(0.5, 0.1, 1), WHOLE, SCREEN), 192)
        self.assertEqual(shown_height(Aim(0.5, 0.1, 3), WHOLE, SCREEN), 576)
        self.assertEqual(shown_height(Aim(0.5, 0.1, 5), WHOLE, SCREEN), 768)


class FilterTests(unittest.TestCase):
    def test_still_camera_has_no_moves(self) -> None:
        scale, pixels, move = Camera(Aim(0.5, 0.5, 2)).filters(view(Place(0, 0, *FRAME)), SCREEN)
        self.assertEqual((scale.partition("=")[0], pixels), ("scale", "format=gbrp"))
        self.assertNotIn("(on-1)", move)
        self.assertIn("st(1,(0.500000))", move)
        self.assertTrue(move.endswith("interpolation=cubic:sense=source:eval=frame"))

    def test_moves_of_the_camera_and_of_the_slot_are_joined(self) -> None:
        camera = Camera(Aim(0.5, 0.5), (Step(10, 5, Aim(0.5, 0.5, 2)), Step(40, 20, Aim(0.2, 0.2, 2))))
        moving = view(Place(0, 0, *FRAME), Place(80, 300, 920, 900))
        move = camera.filters(moving, SCREEN)[-1]
        for start, frames in ((10, 5), (30, 15), (40, 20)):
            self.assertIn(f"((on-1)-{start})/{frames},", move)
