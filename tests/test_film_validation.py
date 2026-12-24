import struct
import tempfile
import unittest
from pathlib import Path

from reelskit.film.spec import FilmSpec
from reelskit.film.validation import validate_film
from support import FONT, film_spec, scene, touch


class FilmValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        touch(self.root / FONT)

    def assert_reported(self, spec: FilmSpec, fragment: str) -> None:
        problems = validate_film(spec, self.root)
        self.assertTrue(any(fragment in problem for problem in problems), problems)

    def test_valid_spec_has_no_problems(self) -> None:
        self.assertEqual(validate_film(film_spec(), self.root), [])

    def test_unsupported_fps_is_reported(self) -> None:
        self.assert_reported(film_spec(fps=29), "fps must be one of: 24, 25, 30, 50, 60")

    def test_scene_past_the_end_is_reported(self) -> None:
        self.assert_reported(film_spec(duration_s=8), "ends after the film")

    def test_text_outside_the_safe_margin_is_reported(self) -> None:
        self.assert_reported(film_spec(scenes=[scene(text="X" * 60, size=120)]), "scene 1: left edge")

    def test_box_outside_the_frame_is_reported(self) -> None:
        box = {"x": 1000, "y": 0, "w": 200, "h": 10, "color": "#FFFFFF"}
        self.assert_reported(film_spec(scenes=[scene(boxes=[box])]), "leaves the frame")

    def logo_problems(self, x: int, y: int, w: int) -> list[str]:
        logo = {"x": x, "y": y, "w": w}
        return validate_film(film_spec(logo="logo.png", scenes=[scene(), scene(logo=logo)]), self.root)

    def test_whole_box_of_a_logo_stays_in_the_frame(self) -> None:
        touch(self.root / "logo.png", b"\x89PNG\r\n\x1a\n" + struct.pack(">I4sII", 13, b"IHDR", 600, 401))
        for x, y, w in ((0, 0, 1080), (480, 1519, 600), (1079, 1919, 1), (0, 1719, 300)):
            with self.subTest(x=x, y=y, w=w):
                self.assertEqual(self.logo_problems(x, y, w), [])
        outside = ((-1, 0, 600, 401), (0, -1, 600, 401), (481, 0, 600, 401), (240, 1520, 600, 401), (0, 1720, 300, 201))
        for x, y, w, height in outside:
            with self.subTest(x=x, y=y, w=w):
                place = f"{w} x {height} px at x {x} and y {y}, the frame is 1080 x 1920 px"
                self.assertEqual(self.logo_problems(x, y, w), [f"the logo in scene 2 leaves the frame: {place}"])

    def test_logo_without_a_width_is_reported(self) -> None:
        touch(self.root / "logo.png")
        for w in (0, -5):
            with self.subTest(w=w):
                self.assertEqual(self.logo_problems(240, 300, w), [f"scene 2: logo w is {w}, it must be at least 1 px"])
        self.assertEqual(len(self.logo_problems(1080, 1920, 0)), 2)

    def test_logo_of_an_unknown_size_is_checked_without_its_height(self) -> None:
        touch(self.root / "logo.png", b"not a picture")
        self.assertEqual(self.logo_problems(240, 1919, 600), [])
        for x, y in ((481, 300), (240, 1920)):
            with self.subTest(x=x, y=y):
                place = f"600 px wide at x {x} and y {y}, the frame is 1080 x 1920 px"
                self.assertEqual(self.logo_problems(x, y, 600), [f"the logo in scene 2 leaves the frame: {place}"])

    def test_missing_files_are_reported(self) -> None:
        self.assert_reported(film_spec(logo="brand/missing.png"), "missing logo file: brand/missing.png")
        self.assert_reported(film_spec(scenes=[scene(font="fonts/Nope.ttf")]), "missing font file: fonts/Nope.ttf")
        self.assert_reported(film_spec(audio={"file": "music/none.mp3"}), "missing audio file: music/none.mp3")

    def test_fades_longer_than_the_film_are_reported(self) -> None:
        touch(self.root / "song.wav")
        self.assertEqual(validate_film(film_spec(audio={"file": "song.wav", "fade_out_s": 15}), self.root), [])
        self.assert_reported(
            film_spec(audio={"file": "song.wav", "fade_in_s": 6, "fade_out_s": 10}), "fades are longer"
        )


if __name__ == "__main__":
    unittest.main()
