import math
import shutil
import tempfile
import unittest
from pathlib import Path

from reelskit.delivery.cover_suggestions import (
    CANDIDATES,
    SUGGESTIONS,
    Look,
    best,
    candidate_times,
    measure,
    parse_looks,
    save_sheet,
    time_of_frame,
)
from reelskit.delivery.runner import run_ffmpeg
from reelskit.delivery.timing import frame_at


class CoverSuggestionTests(unittest.TestCase):
    def test_moments_lie_inside_the_film(self) -> None:
        times = candidate_times(12)
        self.assertEqual(len(times), CANDIDATES)
        self.assertTrue(0 < times[0] < times[-1] < 12)

    def test_time_of_a_frame_leads_back_to_it(self) -> None:
        for fps in (24, 30, 60):
            for frame in range(fps * 3):
                self.assertEqual(frame_at(time_of_frame(frame, fps), 3, fps).first, frame)

    def test_values_of_every_picture_are_read(self) -> None:
        printed = (
            "frame:0 pts:0\nlavfi.signalstats.YAVG=100\nlavfi.blur=4\n"
            "frame:1 pts:1\nlavfi.signalstats.YAVG=20\nlavfi.blur=-nan\n"
        )
        self.assertEqual(parse_looks(printed), [Look(100, 4), Look(20, math.inf)])

    def test_sharp_and_bright_pictures_come_first_and_not_side_by_side(self) -> None:
        looks = [Look(50, 8)] * CANDIDATES
        looks[3], looks[4], looks[10] = Look(200, 4), Look(190, 4), Look(150, 4)
        chosen = best(looks)
        self.assertEqual(chosen[:2], [3, 10])
        self.assertNotIn(4, chosen)
        self.assertEqual(len(chosen), SUGGESTIONS)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
    def test_pictures_are_measured_and_tiled(self) -> None:
        source = ("-f", "lavfi", "-i", "testsrc=size=216x384", "-frames:v", "1", "-c:v", "png", "-f", "image2pipe", "-")
        picture = run_ffmpeg(*source)
        self.assertEqual(len(measure([picture, picture], "png")), 2)
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        out = save_sheet([picture, picture], "png", [0.5, 1.5], folder / "sheet.png")
        self.assertGreater(out.stat().st_size, 0)


if __name__ == "__main__":
    unittest.main()
