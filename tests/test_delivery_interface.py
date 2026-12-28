import contextlib
import io
import shutil
import tempfile
import unittest
from pathlib import Path

from reelskit.cli.app import main
from reelskit.delivery import interface
from support import ROOT


class DescriptionTest(unittest.TestCase):
    def test_a_short_text_stays_whole(self) -> None:
        self.assertEqual(interface.description_lines("Fresh bread\ntoday", 3), ["Fresh bread today"])

    def test_a_long_text_ends_with_more(self) -> None:
        lines = interface.description_lines("bread " * 200, 3)
        self.assertEqual(len(lines), 3)
        self.assertTrue(lines[-1].endswith("… more"))


class LayoutTest(unittest.TestCase):
    def test_three_interfaces(self) -> None:
        self.assertEqual(set(interface.INTERFACES), {"tiktok", "instagram", "youtube"})


class OptionsTest(unittest.TestCase):
    def run_frames(self, *options: str) -> tuple[int, str]:
        output = io.StringIO()
        project = str(ROOT / "examples" / "text-film")
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = main(["frames", project, *options])
        return code, output.getvalue()

    def test_options_that_do_not_go_together(self) -> None:
        for options, message in (
            (("--video",), "--video works only with --interface"),
            (("--interface", "tiktok", "--zones"), "remove --zones"),
            (("--interface", "tiktok", "--ratio", "1:1"), "needs 9:16"),
        ):
            with self.subTest(options=options):
                code, output = self.run_frames(*options)
                self.assertNotEqual(code, 0)
                self.assertIn(message, output)


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is needed")
class PictureTest(unittest.TestCase):
    def test_overlay_and_picture(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            overlay = interface.save_overlay("instagram", "Fresh bread today", folder / "interface.png")
            picture = interface.save_picture("instagram", overlay, [(overlay, 0.25), (overlay, 0.75)], folder / "p.png")
            header = picture.read_bytes()[:24]
            size = tuple(int.from_bytes(header[start : start + 4]) for start in (16, 20))
            self.assertEqual(size, (2 * interface.SHOWN_WIDTH + interface.GAP, interface.SHOWN_HEIGHT))


if __name__ == "__main__":
    unittest.main()
