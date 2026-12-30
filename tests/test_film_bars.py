import subprocess
import unittest
import unittest.mock as mock
from pathlib import Path

from reelskit.film import bars
from reelskit.film.clips import Part, Source, chains
from reelskit.film.scene import Clip

SIZE = (1920, 1080)


class BarsTests(unittest.TestCase):
    def find(self, log: str, code: int = 0) -> bars.Area | None:
        answer = subprocess.CompletedProcess([], code, "", log)
        with (
            mock.patch("shutil.which", return_value="ffmpeg"),
            mock.patch("subprocess.run", return_value=answer),
        ):
            return bars.inside_bars(Path("a.mp4"), SIZE)

    def test_last_area_holds_the_whole_video(self) -> None:
        log = "[cropdetect] crop=1920:800:0:140\n[cropdetect] crop=1920:804:0:138\n"
        self.assertEqual(self.find(log), (0, 138, 1920, 804))

    def test_picture_that_fills_the_frame_has_no_bars(self) -> None:
        self.assertIsNone(self.find("[cropdetect] crop=1920:1076:0:2\n"))

    def test_black_or_unreadable_video_is_refused(self) -> None:
        for code, message in ((0, "it is black"), (1, "cannot read")):
            with self.subTest(code=code), self.assertRaisesRegex(ValueError, message):
                self.find("", code)


class CropTests(unittest.TestCase):
    def test_crop_comes_before_the_fit(self) -> None:
        source = Source(Path("a.mp4"), size=SIZE, duration=10, rate=30)
        clip = Clip("a.mp4", crop=(0, 138, 1920, 804))
        built = chains([Part(clip, source, range(30))], 1, (1080, 1920), 30)[0]
        self.assertIn("crop=1920:804:0:138,scale=", built)

    def test_values_that_do_not_work_are_refused(self) -> None:
        for crop in ((0, 0, 100), (-1, 0, 100, 100), (0, 0, 8, 100)):
            with self.subTest(crop=crop), self.assertRaisesRegex(ValueError, "crop must be"):
                Clip("a.mp4", crop=crop)
        with self.assertRaisesRegex(ValueError, "focus or reframe"):
            Clip("a.mp4", crop=(0, 0, 100, 100), focus=[[0, 5, 5, 2]])
