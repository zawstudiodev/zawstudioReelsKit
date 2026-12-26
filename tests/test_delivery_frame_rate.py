import json
import subprocess
import unittest
from fractions import Fraction
from itertools import accumulate
from pathlib import Path
from unittest import mock

from reelskit.delivery.frame_rate import changing_rate, picture_rate, usual_rate

MP4 = "mov,mp4,m4a,3gp,3g2,mj2"


def times(*parts: tuple[float, int]) -> list[float]:
    """Return the times of pictures from parts with a frame rate and a number of pictures."""
    return [0.0, *accumulate(1 / fps for fps, count in parts for _ in range(count))]


class UsualRateTests(unittest.TestCase):
    def test_rate_that_changes_is_named_after_most_pictures(self) -> None:
        dark = usual_rate(times((30, 100), (17, 40), (24, 30)))
        self.assertAlmostEqual(dark or 0, 30)
        screen = usual_rate(times((60, 100), (0.5, 3), (60, 100)))
        self.assertAlmostEqual(screen or 0, 60)
        self.assertAlmostEqual(usual_rate(times((30, 50), (20, 50))) or 0, 30)

    def test_one_rate_is_not_a_change(self) -> None:
        for fps in (23.976, 25, 29.97, 60, 120, 240):
            with self.subTest(fps=fps):
                exact = times((fps, 200))
                self.assertIsNone(usual_rate(exact))
                self.assertIsNone(usual_rate(round(time, 3) for time in exact))

    def test_lost_pictures_count_only_when_they_are_many(self) -> None:
        self.assertIsNone(usual_rate(times((30, 300), (15, 1), (30, 300))))
        self.assertAlmostEqual(usual_rate(times(*[(30, 9), (15, 1)] * 20)) or 0, 30)

    def test_order_and_repeated_times_do_not_matter(self) -> None:
        self.assertIsNone(usual_rate([0, 0.1, 0.0333, 0.0667, 0.0667, 0.1333]))

    def test_nothing_is_known_about_a_single_picture(self) -> None:
        self.assertIsNone(usual_rate([]))
        self.assertIsNone(usual_rate([1.5]))


class ChangingRateTests(unittest.TestCase):
    """The answer of ffprobe is replaced, so the tests run without it."""

    def setUp(self) -> None:
        self.listed = "\n".join(f"{time:.6f}," for time in times((30, 50), (20, 50)))
        self.answer = subprocess.CompletedProcess([], 0, self.listed, "")
        self.process = self.enterContext(mock.patch("subprocess.run", return_value=self.answer))

    def rate(self, container: str = MP4, **stream: str) -> float | None:
        return changing_rate(Path("clip.mp4"), {"avg_frame_rate": "30/1", "r_frame_rate": "30/1"} | stream, container)

    def test_header_that_lists_every_picture_is_enough(self) -> None:
        self.assertIsNone(self.rate(nb_frames="100"))
        self.process.assert_not_called()

    def test_doubt_is_settled_by_the_times(self) -> None:
        for name, container, stream in (
            ("two rates", MP4, {"nb_frames": "100", "avg_frame_rate": "1200/49"}),
            ("no list of pictures", MP4, {}),
            ("other container", "matroska,webm", {"nb_frames": "100"}),
        ):
            with self.subTest(name):
                self.assertAlmostEqual(self.rate(container, **stream) or 0, 30, delta=0.01)

    def test_missing_times_give_no_answer(self) -> None:
        self.answer.stdout = f"N/A\n{self.listed}"
        self.assertIsNone(self.rate("avi", nb_frames="100"))


class PictureRateTests(unittest.TestCase):
    """Slow motion needs the real number of pictures, whatever the header of the file says."""

    def rate(self, average: str, highest: str, pictures: list[float], container: str = "matroska,webm") -> Fraction:
        stream = {"avg_frame_rate": average, "r_frame_rate": highest}
        header = json.dumps({"streams": [stream], "format": {"format_name": container}})
        listed = "\n".join(f"{time:.3f}," for time in pictures) or "N/A"
        answers = [subprocess.CompletedProcess([], 0, text, "") for text in (header, listed)]
        with mock.patch("subprocess.run", side_effect=answers):
            return picture_rate(Path("clip.webm"))

    def test_header_is_used_when_the_times_agree(self) -> None:
        self.assertEqual(self.rate("30000/1001", "30000/1001", times((29.97, 60))), Fraction(30000, 1001))
        self.assertEqual(self.rate("30/1", "30/1", [], "avi"), 30)

    def test_times_decide_when_the_header_is_empty_or_wrong(self) -> None:
        for average in ("0/0", "1000/1"):
            with self.subTest(average=average):
                self.assertAlmostEqual(self.rate(average, "1000/1", times((60, 120))), 60, delta=0.1)

    def test_changing_rate_counts_as_the_usual_one(self) -> None:
        self.assertAlmostEqual(self.rate("40/1", "60/1", times((60, 100), (10, 20))), 60, delta=0.1)


if __name__ == "__main__":
    unittest.main()
