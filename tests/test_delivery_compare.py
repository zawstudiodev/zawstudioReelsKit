import shutil
import tempfile
import unittest
from pathlib import Path

from reelskit.delivery import compare
from reelskit.delivery.runner import run_ffmpeg


class SpansTest(unittest.TestCase):
    def test_equal_frames_give_no_part(self) -> None:
        self.assertEqual(compare.spans([1.0] * 5, [0] * 5, 10), [])

    def test_close_frames_make_one_part_with_its_worst_frame(self) -> None:
        ssim = [1.0, 0.98, 1.0, 0.97, *[1.0] * 20, 1.0]
        blocks = [0, 10, 0, 90, *[0] * 20, 40]
        found = compare.spans(ssim, blocks, 10)
        self.assertEqual([(span.start, span.end, span.frame) for span in found], [(0.1, 0.4, 3), (2.4, 2.5, 24)])

    def test_the_sheet_takes_the_biggest_parts_in_film_order(self) -> None:
        found = [compare.Span(index, index + 1, index, 0.9, index) for index in range(9)]
        self.assertEqual([span.frame for span in compare.biggest(found)], [3, 4, 5, 6, 7, 8])

    def test_facts(self) -> None:
        first = compare.Film(8, 1080, 1920, 30, "h264", "aac", 1.0, -14.0)
        self.assertEqual(compare.fact_differences(first, first), [])
        second = compare.Film(9, 720, 1280, 25, "h264", "", 2.0, None)
        self.assertEqual(len(compare.fact_differences(first, second)), 5)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg is not installed")
class FilmTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def film(self, name: str, top: int) -> Path:
        out = self.folder / name
        box = f"drawbox=x=300:y={top}:w=120:h=30:color=white:t=fill:enable='gte(t,1)'"
        run_ffmpeg("-f", "lavfi", "-i", "color=c=navy:s=720x1280:d=2:r=10", "-vf", box, "-c:v", "libx264", out)
        return out

    def test_two_equal_renders_show_no_difference(self) -> None:
        first, second = self.film("a.mp4", 400), self.film("b.mp4", 400)
        film = compare.read_film(first)
        self.assertEqual(compare.picture_differences(first, second, film), [])

    def test_a_shape_moved_by_ten_pixels_is_found_with_its_time(self) -> None:
        first, second = self.film("a.mp4", 400), self.film("b.mp4", 410)
        film = compare.read_film(first)
        [span] = compare.picture_differences(first, second, film)
        self.assertEqual((span.start, span.end), (1.0, 2.0))
        sheet = compare.save_sheet(first, second, film, [span], self.folder / "sheet.png")
        self.assertTrue(sheet.is_file())


if __name__ == "__main__":
    unittest.main()
