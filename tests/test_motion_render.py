import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelskit.delivery.profiles import QUALITIES
from reelskit.delivery.timing import Span
from reelskit.motion import render
from reelskit.motion.render import FFMPEG, _segment_list
from reelskit.motion.spec import MotionSpec

FOLDER = "O'Neil zażółć gęślą"


class LightCopyTests(unittest.TestCase):
    def test_only_a_draft_and_a_part_of_the_film_use_light_copies(self) -> None:
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name in ("_require_tools", "read_cues", "compose_track"):
            self.enterContext(mock.patch.object(render, name))
        capture = self.enterContext(mock.patch.object(render, "_capture", side_effect=KeyboardInterrupt))
        for quality, span, expected in (
            ("standard", None, False),
            ("master", None, False),
            ("draft", None, True),
            ("master", Span(0, 30, 30), True),
        ):
            with self.subTest(quality=quality, span=span), self.assertRaises(KeyboardInterrupt):
                render.render(MotionSpec("a.html", 3), root, root / "a.mp4", quality=QUALITIES[quality], span=span)
            self.assertEqual(capture.call_args.kwargs["for_preview"], expected)


class SegmentListTests(unittest.TestCase):
    def test_segments_are_listed_by_name_only(self) -> None:
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / FOLDER
        folder.mkdir()
        listing = _segment_list(folder, [folder / "000000.mp4", folder / "000024.mp4"])
        self.assertEqual(listing.parent, folder)
        self.assertEqual(listing.read_text(encoding="utf-8"), "file '000000.mp4'\nfile '000024.mp4'\n")

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_ffmpeg_joins_segments_in_a_folder_with_an_apostrophe_and_polish_letters(self) -> None:
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / FOLDER
        folder.mkdir()
        segments = [folder / f"{start:06d}.mp4" for start in (0, 24)]
        for segment in segments:
            source = "color=black:size=64x64:rate=10:duration=0.2"
            subprocess.run([*FFMPEG, "-f", "lavfi", "-i", source, str(segment)], check=True, capture_output=True)
        joined = folder / "joined.mp4"
        command = [*FFMPEG, "-f", "concat", "-safe", "0", "-i", str(_segment_list(folder, segments))]
        result = subprocess.run([*command, "-c", "copy", str(joined)], capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
        self.assertGreater(joined.stat().st_size, 0)
