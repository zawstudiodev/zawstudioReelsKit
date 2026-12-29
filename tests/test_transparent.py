import argparse
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelskit.cli import transparent
from reelskit.motion import backdrop, render
from reelskit.motion.spec import MotionSpec
from reelskit.standards import CLEAR_CHECK_MOMENTS
from support import touch


def options(**values: object) -> argparse.Namespace:
    given = {"stems": False, "max_size": None, "keep": None, "codec": None, "quality": None}
    return argparse.Namespace(**given | values)


class TransparentTests(unittest.TestCase):
    def test_only_animated_films_can_be_transparent(self) -> None:
        with self.assertRaisesRegex(ValueError, "only with motion.json"):
            transparent.refuse(options(), Path("data/film.json"))

    def test_options_of_the_mp4_file_are_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, "--max-size, --keep: not used with --transparent"):
            transparent.refuse(options(max_size=1, keep=True), Path("data/motion.json"))
        with self.assertRaisesRegex(ValueError, "--codec, --quality auto: not used with --transparent"):
            transparent.refuse(options(codec="h265", quality="auto"), Path("data/motion.json"))

    def test_the_name_chooses_mov_webm_or_a_new_folder(self) -> None:
        for name in ("title.mov", "title.WEBM", "frames"):
            self.assertEqual(transparent.output(Path(name)), Path(name))
        with self.assertRaisesRegex(ValueError, "not .mp4"):
            transparent.output(Path("title.mp4"))
        with tempfile.TemporaryDirectory() as folder:
            touch(Path(folder) / "old.png")
            with self.assertRaisesRegex(ValueError, "is not empty"):
                transparent.output(Path(folder))

    def test_motion_blur_is_averaged_premultiplied(self) -> None:
        spec = MotionSpec(page="index.html", duration=2, samples=4)
        clear = " ".join(render._chunk_command(spec, range(24, 48), Path("000024.mp4"), clear=True))
        self.assertIn("premultiply=inplace=1,tmix=frames=4", clear)
        self.assertIn("unpremultiply=inplace=1", clear)
        self.assertTrue(clear.endswith("-c:v png -start_number 24 %06d.png"))

    def test_a_film_with_five_opaque_pictures_is_covered(self) -> None:
        spec = MotionSpec(page="index.html", duration=2)
        camera = mock.Mock()
        header = b"\x89PNG\r\n\x1a\n" + bytes(17)
        camera.shoot.return_value = header + b"\x02"
        self.assertEqual(backdrop.painted_background(camera, spec), (backdrop.PAINTED, 0.0))
        self.assertEqual(camera.shoot.call_count, CLEAR_CHECK_MOMENTS)
        camera.shoot.side_effect = [header + b"\x02", header + b"\x06"]
        self.assertIsNone(backdrop.painted_background(camera, spec))

    def test_a_normal_render_keeps_its_chunks(self) -> None:
        spec = MotionSpec(page="index.html", duration=2, samples=4)
        command = " ".join(render._chunk_command(spec, range(24), Path("a.mp4"), clear=False))
        self.assertNotIn("premultiply", command)
        self.assertIn("-c:v mjpeg", command)
        self.assertIn("format=yuv444p", command)


if __name__ == "__main__":
    unittest.main()
