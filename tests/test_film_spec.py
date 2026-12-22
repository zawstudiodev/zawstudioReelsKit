import unittest

from reelskit.film.spec import FilmSpec, Scene
from support import FONT, film_spec, scene


class FilmSpecTests(unittest.TestCase):
    def test_missing_fields_are_named(self) -> None:
        with self.assertRaisesRegex(ValueError, "background, font, scenes"):
            FilmSpec.from_dict({"duration_s": 5, "fps": 30, "size": [1080, 1920]})

    def test_unknown_scene_field_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "invalid scene"):
            film_spec(scenes=[scene(speed=2)])

    def test_scene_rejects_bad_times_and_colors(self) -> None:
        with self.assertRaises(ValueError):
            Scene(start=5, end=2, text="x")
        with self.assertRaises(ValueError):
            Scene(start=0, end=2, text="x", color="red")

    def test_box_color_must_be_hex(self) -> None:
        with self.assertRaisesRegex(ValueError, "invalid box color"):
            film_spec(scenes=[scene(boxes=[{"x": 0, "y": 0, "w": 1, "h": 1, "color": "blue"}])])

    def test_main_and_scene_fonts_are_mapped_once(self) -> None:
        bold = scene(font="fonts/Bold.ttf")
        spec = film_spec(scenes=[bold, bold, scene()])
        self.assertEqual(spec.fonts, {FONT: "font0.ttf", "fonts/Bold.ttf": "font1.ttf"})


if __name__ == "__main__":
    unittest.main()
