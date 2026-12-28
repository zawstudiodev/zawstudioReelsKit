import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from reelskit.cli.app import main
from reelskit.project.canvas import choose_font


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
class ContrastCommandTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.enterContext(contextlib.chdir(directory.name))
        self.data = Path("work/projects/t/data")
        self.data.mkdir(parents=True)
        (self.data / "reel.json").write_text('{"slug": "t", "format": "9:16"}', encoding="utf-8")
        try:
            shutil.copyfile(choose_font(["White"]), "font.ttf")
        except (OSError, ValueError) as error:
            self.skipTest(str(error))

    def measured(self, **second: object) -> tuple[int, str]:
        light = [{"x": 0, "y": 0, "w": 1080, "h": 1920, "color": "#F0F0F0"}]
        scene = {"start": 0, "end": 2, "text": "Winter sale", "color": "#FFFFFF", "boxes": light}
        film = {
            "duration_s": 4,
            "size": [1080, 1920],
            "background": "#101010",
            "font": "font.ttf",
            "scenes": [scene, scene | {"start": 2, "end": 4, "text": "Come in"} | second],
        }
        (self.data / "film.json").write_text(json.dumps(film), encoding="utf-8")
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = main(["contrast", "work/projects/t"])
        return code, output.getvalue()

    def test_white_text_on_a_light_picture_is_found_with_its_scene_and_time(self) -> None:
        code, output = self.measured(plate={"color": "#000000", "opacity": 1})
        self.assertEqual(code, 1, output)
        self.assertRegex(output, r'scene 1 "Winter sale": contrast 1\.1:1 at [\d.]+ s on #F0F0F0')
        self.assertNotIn("Come in", output)

    def test_text_with_a_dark_plate_or_on_a_dark_picture_passes(self) -> None:
        code, output = self.measured(boxes=[], text="Come in")
        self.assertIn("scene 1", output)
        self.assertNotIn("scene 2", output)
        self.assertEqual(code, 1)

    def test_a_plate_is_not_measured_while_its_text_comes_or_leaves(self) -> None:
        plate = {"color": "#000000", "opacity": 1}
        code, output = self.measured(plate=plate, enter="slide-up", exit="fade", fade_s=0)
        self.assertNotIn("scene 2", output)
        self.assertEqual(code, 1, output)
