import shutil
import tempfile
import unittest
from pathlib import Path

from reelskit.delivery import cover_compare
from reelskit.delivery.profiles import RATIOS
from reelskit.delivery.runner import run_ffmpeg
from reelskit.project.margins import Element


def text(name: str, y: float, size: float = 90, x: float = 200) -> cover_compare.Text:
    return cover_compare.Text(Element(name=name, x=x, width=600, y=y, height=size), size)


class TextCheckTest(unittest.TestCase):
    def test_text_outside_the_grid_is_named(self) -> None:
        ratio = RATIOS["9:16"]
        texts = [text("top", 100), text("middle", 900), text("bottom", 1650), text("edge", 240)]
        self.assertEqual(cover_compare.cut_by_grid(texts, ratio), ["top", "bottom"])

    def test_a_wide_frame_is_cut_at_the_sides(self) -> None:
        ratio = RATIOS["16:9"]
        self.assertEqual(cover_compare.cut_by_grid([text("wide", 500, x=100)], ratio), ["wide"])

    def test_small_text_is_named(self) -> None:
        found = cover_compare.small_texts([text("big", 900, 90), text("small", 900, 40)], RATIOS["9:16"])
        self.assertEqual([name for name, _ in found], ["small"])
        self.assertAlmostEqual(found[0][1], 40 * 130 / 1080)


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
class SheetTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def picture(self, source: str, name: str) -> Path:
        out = self.folder / name
        run_ffmpeg("-f", "lavfi", "-i", source, "-frames:v", "1", out)
        return out

    def test_three_covers_stand_side_by_side(self) -> None:
        pictures = [self.picture("testsrc2=s=1080x1920", f"{index}.png") for index in range(3)]
        out = cover_compare.save_sheet(pictures, [1.2, 4.5, 9], self.folder / "sheet.png")
        header = out.read_bytes()[16:24]
        self.assertEqual(int.from_bytes(header[:4]), 3 * cover_compare.COLUMN)

    def test_a_flat_picture_has_little_contrast(self) -> None:
        flat = cover_compare.measure(self.picture("color=c=gray:s=1080x1920", "flat.png"))
        sharp = cover_compare.measure(self.picture("testsrc2=s=1080x1920", "sharp.png"))
        self.assertTrue(cover_compare.little_contrast(flat))
        self.assertFalse(cover_compare.little_contrast(sharp))


if __name__ == "__main__":
    unittest.main()
