import unittest
from pathlib import Path
from unittest import mock

from reelskit.delivery import sharpness


class SharpnessTests(unittest.TestCase):
    def test_width_of_the_edges_is_read_from_the_report(self) -> None:
        for report, width in (
            (b"frame:0    pts:0       pts_time:0\nlavfi.blur=5.086153\n", 5.086153),
            (b"frame:0    pts:0       pts_time:0\nlavfi.blur=-nan(ind)\n", None),
            (b"frame:0    pts:0       pts_time:0\nlavfi.blur=nan\n", None),
            (b"", None),
        ):
            with self.subTest(report), mock.patch.object(sharpness, "run_ffmpeg", return_value=report):
                self.assertEqual(sharpness.edge_width(Path("cover.png")), width)


if __name__ == "__main__":
    unittest.main()
