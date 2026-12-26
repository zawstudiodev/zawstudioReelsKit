import tempfile
import unittest
from collections.abc import Callable
from math import log
from pathlib import Path
from unittest import mock

from reelskit import standards
from reelskit.film import color_match
from reelskit.film.clip_look import MIDDLE, Correction, Look
from reelskit.film.clips import Source
from reelskit.film.color_match import Colors, Match, Pictures, match, measure
from support import cube_file

SCENE = tuple((value, value * 0.8, value * 0.6 + 20) for value in range(40, 200, 5))
PLAIN = Colors((-1.0, -1.1, -1.2), 0.4)


def changed(color: tuple[float, ...], light: tuple[float, ...], contrast: float) -> list[float]:
    """Give each color more light and move it away from middle gray, as the camera of another clip can do."""
    values = (value / 255 * gain ** (1 / 2.2) for value, gain in zip(color, light, strict=True))
    return [255 * MIDDLE * (value / MIDDLE) ** contrast for value in values]


class MeasureTests(unittest.TestCase):
    def measured(self, *pixels: tuple[float, ...], look: Look | None = None) -> Colors:
        data = bytes(round(value) for pixel in pixels for value in pixel)
        with mock.patch.object(color_match, "run_ffmpeg", return_value=data) as self.process:
            return measure(Pictures(Path("folder/clip"), look or Look()), "sea.mp4")

    def test_mean_and_spread_are_logarithms(self) -> None:
        colors = self.measured((100, 100, 200), (50, 100, 50))
        expected = [log(100 / 255) - log(2) / 2, log(100 / 255), log(200 / 255) - log(4) / 2]
        for mean, value in zip(colors.means, expected, strict=True):
            self.assertAlmostEqual(mean, value)
        self.assertAlmostEqual(colors.spread, (((log(2) / 2) ** 2 + (log(4) / 2) ** 2) / 3) ** 0.5)

    def test_pixels_without_detail_do_not_count(self) -> None:
        useful = (100, 90, 80)
        self.assertEqual(self.measured((7, 90, 90), useful, (90, 251, 90)), self.measured(useful))
        self.assertNotEqual(self.measured((8, 90, 250), useful), self.measured(useful))
        with self.assertRaisesRegex(ValueError, r"^sea\.mp4 is too dark or too bright to measure its colors$"):
            self.measured((0, 0, 0), (255, 255, 255))

    def test_correction_of_the_clip_is_a_part_of_the_measurement(self) -> None:
        look = Look(Correction("sea.mp4", 1))
        self.measured((100, 90, 80), look=look)
        command = " ".join(map(str, self.process.call_args.args))
        self.assertIn(f"-i clip/%d.png -vf {','.join(look.steps('clip.cube'))},scale=64:64:flags=area", command)
        self.assertEqual(self.process.call_args.kwargs["folder"], Path("folder"))

    def test_change_of_a_camera_is_found_and_taken_back(self) -> None:
        for light, contrast, expected in (
            ((1, 1, 1), 1, Correction("a", 0, 1, 1, 1)),
            ((0.5, 0.5, 0.5), 1, Correction("a", 1, 1, 1, 1)),
            ((1.25, 1, 0.8), 1, Correction("a", 0, 1, 0.8, 1.25)),
            ((1, 1, 1), 0.8, Correction("a", 0, 1.25, 1, 1)),
        ):
            with self.subTest(light=light, contrast=contrast):
                clip = self.measured(*(tuple(changed(color, light, contrast)) for color in SCENE))
                found = match("a", clip, self.measured(*SCENE))
                self.assertEqual(found.limited, ())
                for name in ("exposure", "contrast", "red", "blue"):
                    value = getattr(found.correction, name)
                    self.assertAlmostEqual(value, getattr(expected, name), delta=0.02, msg=name)


class MatchTests(unittest.TestCase):
    def test_equal_clips_need_no_correction(self) -> None:
        self.assertEqual(match("a.mp4", PLAIN, PLAIN), Match(Correction("a.mp4")))

    def test_every_value_has_a_limit(self) -> None:
        limits = standards.MATCH_MAX_STOPS, standards.MATCH_MAX_CONTRAST, standards.MATCH_MAX_COLOR_GAIN
        self.assertEqual(limits, (2, 1.4, 1.6))
        red, green, blue = PLAIN.means
        for target, expected, limited in (
            (Colors((red + 2, green + 2, blue + 2), 0.4), Correction("a", 2), ("exposure",)),
            (Colors((red - 2, green - 2, blue - 2), 0.4), Correction("a", -2), ("exposure",)),
            (Colors((red + 1, green, blue - 1), 0.4), Correction("a", red=1.6, blue=0.62), ("red", "blue")),
        ):
            with self.subTest(limited=limited):
                self.assertEqual(match("a", PLAIN, target), Match(expected, limited))
        for spread, contrast in ((4, 1.4), (0.01, 0.71)):
            found = match("a", PLAIN, Colors(PLAIN.means, spread))
            self.assertEqual((found.correction.contrast, found.limited), (contrast, ("contrast",)))

    def test_clip_of_one_color_keeps_its_contrast(self) -> None:
        for clip, target in ((Colors(PLAIN.means, 0), PLAIN), (PLAIN, Colors(PLAIN.means, 0))):
            self.assertEqual(match("a", clip, target), Match(Correction("a")))


class PictureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.commands: list[list[str]] = []

    def take(self, run: Callable[..., bytes]) -> None:
        source = Source(Path("sea.mp4"), (1920, 1080), 18)
        with (
            mock.patch.object(color_match, "read_source", return_value=source),
            mock.patch.object(color_match, "run_ffmpeg", side_effect=run),
        ):
            color_match.take_pictures(Path("sea.mp4"), self.folder / "clip")

    def test_pictures_come_from_the_whole_clip(self) -> None:
        def run(*arguments: str | Path) -> bytes:
            self.commands.append(list(map(str, arguments)))
            Path(arguments[-1]).write_bytes(b"x")
            return b""

        self.take(run)
        self.assertEqual([float(command[1]) for command in self.commands], list(range(1, 18, 2)))
        names = [Path(command[-1]).name for command in self.commands]
        self.assertEqual(names, [f"{number}.png" for number in range(9)])

    def test_long_last_picture_counts_for_every_moment_in_it(self) -> None:
        def run(*arguments: str | Path) -> bytes:
            if float(str(arguments[1])) < 6:
                Path(arguments[-1]).write_bytes(str(arguments[1]).encode())
            return b""

        self.take(run)
        shown = [(self.folder / f"clip/{number}.png").read_bytes() for number in range(9)]
        self.assertEqual(shown, [b"1.000", b"3.000", *[b"5.000"] * 7])

    def test_clip_without_a_first_picture_is_named(self) -> None:
        with self.assertRaisesRegex(ValueError, r"^sea\.mp4 has no picture at 1\.00 s, it is damaged or too short$"):
            self.take(lambda *_: b"")

    def test_sheet_gives_every_column_its_own_look(self) -> None:
        lut = cube_file(self.folder / "warm.cube")
        columns = [Pictures(self.folder / "clip", Look()), Pictures(self.folder / "other", Look(lut=lut))]
        with mock.patch.object(color_match, "run_ffmpeg") as process:
            color_match.save_sheet(columns, self.folder / "match.png")
        first, second, _ = process.call_args.args[process.call_args.args.index("-filter_complex") + 1].split(";")
        self.assertNotIn("lut3d", first)
        self.assertIn("lut3d=other.cube:", second)
        self.assertEqual({file.name for file in self.folder.iterdir()}, {"warm.cube", "other.cube"})


if __name__ == "__main__":
    unittest.main()
