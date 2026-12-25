import unittest
from math import log10

from reelskit.film.spec import FilmSpec, Scene
from support import FONT, film_spec, scene


class FilmSpecTests(unittest.TestCase):
    def test_missing_fields_are_named(self) -> None:
        with self.assertRaisesRegex(ValueError, "background, font, scenes"):
            FilmSpec.from_dict({"duration_s": 5, "fps": 30, "size": [1080, 1920]})

    def test_unknown_scene_field_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "scenes item 1: unknown fields: speed"):
            film_spec(scenes=[scene(speed=2)])

    def test_scene_rejects_bad_times_and_colors(self) -> None:
        with self.assertRaises(ValueError):
            Scene(start=5, end=2, text="x")
        with self.assertRaises(ValueError):
            Scene(start=0, end=2, text="x", color="red")

    def test_only_a_scene_with_a_clip_can_go_without_text(self) -> None:
        clip = {"file": "clip.mp4"}
        shown = film_spec(scenes=[{"start": 0, "end": 2, "clip": clip}]).scenes[0]
        self.assertEqual((shown.text, shown.lines, shown.estimated_width()), ("", [], 0))
        for wrong in ({}, {"text": " \n"}):
            with (
                self.subTest(wrong),
                self.assertRaisesRegex(ValueError, "text cannot be empty, only a scene with a clip can go without it"),
            ):
                film_spec(scenes=[{"start": 0, "end": 2} | wrong])
        with self.assertRaisesRegex(ValueError, "scene 'clip.mp4': start must be lower than end"):
            film_spec(scenes=[{"start": 2, "end": 1, "clip": clip}])

    def test_wrong_clip_values_are_named(self) -> None:
        for field, value, message in (
            ("from_s", -1, "from_s cannot be negative"),
            ("fit", "fill", "fit must be cover or contain, not 'fill'"),
            ("volume", 1.1, "volume must be from 0"),
            ("volume", -0.1, "volume must be from 0"),
            ("speed", 2, "unknown fields: speed"),
        ):
            with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, message):
                film_spec(scenes=[scene(clip={"file": "clip.mp4", field: value})])

    def test_loudest_sound_of_the_film_sets_its_loudness(self) -> None:
        for audio, volumes, loudest in (
            (None, (), 1),
            (None, (0, 0), 1),
            (None, (0, 0.2), 0.2),
            (0.5, (0,), 0.5),
            (0.1, (0.3, 0.2), 0.3),
            (0.5, (1,), 1),
        ):
            with self.subTest(audio=audio, volumes=volumes):
                scenes = [scene(clip={"file": "clip.mp4", "volume": volume}) for volume in volumes]
                own = {"audio": {"file": "song.mp3", "volume": audio}} if audio else {}
                spec = film_spec(scenes=[scene(), *scenes], **own)
                self.assertAlmostEqual(spec.expected_lufs, -14 + 20 * log10(loudest))

    def test_box_color_must_be_hex(self) -> None:
        with self.assertRaisesRegex(ValueError, "invalid box color"):
            film_spec(scenes=[scene(boxes=[{"x": 0, "y": 0, "w": 1, "h": 1, "color": "blue"}])])

    def test_main_and_scene_fonts_are_mapped_once(self) -> None:
        bold = scene(font="fonts/Bold.ttf")
        spec = film_spec(scenes=[bold, bold, scene()])
        self.assertEqual(spec.fonts, {FONT: "font0.ttf", "fonts/Bold.ttf": "font1.ttf"})


if __name__ == "__main__":
    unittest.main()
