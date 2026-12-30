import contextlib
import shutil
import subprocess
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from reelskit.delivery.encoding import save_8_bit, video_arguments, video_filter
from reelskit.delivery.profiles import QUALITIES, SIZES

DEEP = replace(QUALITIES["draft"], codec="hevc", depth=10)


def probe(file: Path) -> str:
    entries = "stream=codec_name,pix_fmt,color_space,color_transfer,color_primaries,color_range"
    command = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", entries, "-of", "csv=p=0"]
    return subprocess.run([*command, str(file)], capture_output=True, text=True, check=True).stdout.strip()


class DepthTests(unittest.TestCase):
    def test_ten_bits_reach_the_filters(self) -> None:
        self.assertIn("format=yuv420p10le", video_filter(720, 1280, depth=10))
        self.assertIn("format=yuv420p,", video_filter(720, 1280))

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is needed")
    def test_film_and_copy_have_their_depth_and_tags(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        try:
            arguments = video_arguments(30, SIZES["720p"], DEEP)
        except RuntimeError as error:
            raise unittest.SkipTest(str(error)) from error
        source = "color=c=0x102030:s=128x128:r=30:d=0.5,format=rgb24"
        command = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", source, "-vf", video_filter(128, 128, depth=10)]
        subprocess.run([*command, *arguments, "film.mp4"], check=True)
        copy = save_8_bit(Path("film.mp4"), 30, SIZES["720p"], DEEP)
        self.assertEqual("hevc,yuv420p10le,tv,bt709,bt709,bt709", probe(Path("film.mp4")))
        self.assertEqual("h264,yuv420p,tv,bt709,bt709,bt709", probe(copy))
