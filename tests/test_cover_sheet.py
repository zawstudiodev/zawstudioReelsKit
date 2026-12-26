import re
import tempfile
import unittest
from itertools import pairwise
from pathlib import Path
from unittest import mock

from reelskit.delivery import stills
from reelskit.delivery.text_frame import TextFrame
from reelskit.project import cover_sheet
from reelskit.project.canvas import Canvas
from reelskit.project.cover_check import Cover
from reelskit.standards import LAYOUT_SIZE

OVERLAY = re.compile(r"overlay=(\d+):(\d+)")
SCALE = re.compile(rf"({re.escape(stills.GRID_CROP)},)?scale=(\d+):(\d+)")


class CoverSheetTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.object(cover_sheet, "choose_font", return_value=Path("a.ttf")))
        self.enterContext(mock.patch.object(Canvas, "save", autospec=True, side_effect=self.keep))
        self.export = self.enterContext(mock.patch.object(stills, "export", side_effect=lambda _, out: out))
        self.ffmpeg = self.enterContext(mock.patch.object(cover_sheet, "run_ffmpeg"))

    def keep(self, canvas: Canvas, out: Path, _: Path) -> Path:
        self.canvas = canvas
        return out

    def save(self, *moments: float | None) -> tuple[list[str], str]:
        """Save a sheet and return the pictures that it reads and its filter graph."""
        frames = [TextFrame(Path(f"{moment}.png"), Path(), Path(), *LAYOUT_SIZE) for moment in moments]
        covers = [Cover(moment, frame, (), None) for moment, frame in zip(moments, frames, strict=True)]
        out = self.folder / "covers.png"
        self.assertEqual(cover_sheet.save_sheet(covers, out), out)
        arguments = list(map(str, self.ffmpeg.call_args.args))
        inputs = [Path(file).name for name, file in pairwise(arguments) if name == "-i"]
        return inputs, arguments[arguments.index("-filter_complex") + 1]

    def test_every_cover_is_shown_in_three_sizes(self) -> None:
        inputs, graph = self.save(1, 2.5, None)
        self.assertEqual(inputs, ["empty.png", "1.png", "2.5.png", "None.png"])
        sizes = [(bool(crop), int(width), int(height)) for crop, width, height in SCALE.findall(graph)]
        self.assertEqual(sizes, [(False, 432, 768), (True, 432, 576), (True, 142, 189)] * 3)

    def test_covers_do_not_overlap_and_stay_on_the_sheet(self) -> None:
        _, graph = self.save(1, 2, 3, 4, 5, 6)
        places = [(int(x), int(y)) for x, y in OVERLAY.findall(graph)]
        sizes = [(int(width), int(height)) for _, width, height in SCALE.findall(graph)]
        boxes = [(x, y, x + width, y + height) for (x, y), (width, height) in zip(places, sizes, strict=True)]
        for index, (left, top, right, bottom) in enumerate(boxes):
            self.assertLessEqual(right, self.canvas.width)
            self.assertLessEqual(bottom, self.canvas.height)
            for other in boxes[index + 1 :]:
                apart = right <= other[0] or other[2] <= left or bottom <= other[1] or other[3] <= top
                self.assertTrue(apart, (boxes[index], other))

    def test_covers_are_named_by_their_number_and_moment(self) -> None:
        self.save(1.5, None)
        self.assertEqual([label.text for label in self.canvas.labels][:2], ["1:  1.5 s", "2:  own cover"])


if __name__ == "__main__":
    unittest.main()
