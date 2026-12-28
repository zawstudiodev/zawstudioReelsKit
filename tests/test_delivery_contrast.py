import shutil
import tempfile
import unittest
from pathlib import Path

from reelskit.delivery import contrast
from reelskit.delivery.runner import run_ffmpeg

WHITE, BLACK = (255, 255, 255), (0, 0, 0)


def _picture(*colors: tuple[int, int, int]) -> contrast.Picture:
    """One row of cells."""
    return contrast.Picture(len(colors), 1, bytes(channel for color in colors for channel in color))


def _ink(name: str = "scene 1", size: float = 80) -> contrast.Ink:
    return contrast.Ink(name, (0, 0, 40, 4), WHITE, size)


class ContrastTests(unittest.TestCase):
    def test_the_ratio_and_the_apca_value_of_black_and_white(self) -> None:
        self.assertAlmostEqual(contrast.wcag(WHITE, BLACK), 21)
        self.assertAlmostEqual(contrast.apca(BLACK, WHITE), 106, delta=0.5)
        self.assertAlmostEqual(contrast.apca(WHITE, BLACK), -108, delta=0.5)
        self.assertEqual(contrast.apca(WHITE, WHITE), 0)

    def test_colors_are_read_with_their_opacity(self) -> None:
        self.assertEqual(contrast.parse_color("#FF8000"), ((255, 128, 0), 1.0))
        self.assertEqual(contrast.parse_color("#00000000"), (BLACK, 0.0))

    def test_a_part_of_the_line_on_a_light_picture_makes_it_unreadable(self) -> None:
        found = contrast.measure(_ink(), _picture(*[BLACK] * 7, *[WHITE] * 3), 1.5)
        assert found is not None
        self.assertEqual((found.second, found.contrast, found.behind, found.readable), (1.5, 1.0, WHITE, False))

    def test_a_few_bad_pixels_do_not_count(self) -> None:
        found = contrast.measure(_ink(), _picture(*[BLACK] * 19, WHITE), 0)
        assert found is not None
        self.assertEqual((round(found.contrast), found.readable), (21, True))

    def test_small_text_needs_more_contrast_than_large_text(self) -> None:
        grey = _picture((130, 130, 130))
        large, small = (contrast.measure(_ink(size=size), grey, 0) for size in (80, 40))
        assert large is not None and small is not None
        self.assertEqual((large.needed, large.readable, small.needed, small.readable), (3.0, True, 4.5, False))

    def test_an_outline_of_the_letters_counts(self) -> None:
        found = contrast.measure(_ink()._replace(outline=BLACK), _picture(WHITE), 0)
        assert found is not None
        self.assertEqual((found.behind, found.readable), (BLACK, True))

    def test_a_line_outside_the_picture_is_not_measured(self) -> None:
        self.assertIsNone(contrast.measure(_ink()._replace(box=(100, 100, 10, 10)), _picture(WHITE), 0))

    def test_the_worst_moment_of_each_text_is_kept(self) -> None:
        light, dark = _picture(WHITE), _picture(BLACK)
        moments = [(_ink(), dark, 1.0), (_ink(), light, 2.0), (_ink("scene 2"), dark, 3.0), (_ink(), dark, 4.0)]
        found = contrast.worst(f for ink, picture, at in moments if (f := contrast.measure(ink, picture, at)))
        self.assertEqual([(f.name, f.second) for f in found], [("scene 1", 2.0), ("scene 2", 3.0)])

    def test_the_proposed_plate_is_the_shade_that_the_letters_read_best_on(self) -> None:
        for color, plate in ((WHITE, "#000000"), ((20, 20, 20), "#FFFFFF")):
            found = contrast.measure(_ink()._replace(color=color), _picture(color), 0)
            assert found is not None
            self.assertEqual(contrast.better_color(found), plate)

    def test_moments_include_the_last_one(self) -> None:
        self.assertEqual(contrast.moments(0, 1.2, 0.5), [0, 0.5, 1.0, 1.2])
        self.assertEqual(contrast.moments(0, 1, 0.5), [0, 0.5, 1.0])
        self.assertEqual(contrast.moments(2, 2, 0.5), [2])
        self.assertEqual(contrast.moments(3, 2, 0.5), [])

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
    def test_a_frame_is_read_in_cells(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "frame.png"
            run_ffmpeg("-f", "lavfi", "-i", "color=c=white:s=64x128", "-frames:v", "1", path)
            picture = contrast.read_picture(path, 64, 128)
        self.assertEqual((picture.width, picture.height, len(picture.data)), (16, 32, 16 * 32 * 3))
        self.assertEqual(picture.cells((0, 0, 8, 4)), [WHITE, WHITE])
