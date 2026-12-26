import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.delivery.profiles import SIZES
from reelskit.delivery.text_frame import ShownText
from reelskit.motion import text_frames
from reelskit.motion.safe_area import TextBox
from reelskit.motion.spec import MotionSpec

BOX = TextBox("/0", "Order today", 200, 500, 800, 600, size=90, weight=700)


class MotionTextFrameTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.camera = mock.Mock()
        self.camera.photograph.side_effect = lambda time: str(self.camera.photograph.call_count).encode()

    def draw(self, *boxes: TextBox) -> list[Any]:
        found = {"boxes": [asdict(box) for box in boxes], "unread": False}
        self.camera.ask.side_effect = lambda _, script, __: found if "boxes" in script else None
        study = mock.patch.object(text_frames, "study", side_effect=lambda *arguments: arguments[-1](self.camera))
        with study:
            return text_frames.text_frames(MotionSpec("a.html", 4), Path(), [1, 2.5], self.folder, SIZES["1080p"])

    def test_moment_is_photographed_with_its_letters_and_then_restored(self) -> None:
        first, second = self.draw(BOX)
        self.assertEqual(first.texts, (ShownText("Order today", 200, 500, 800, 600, 90, bold=True),))
        self.assertEqual((first.width, first.height), (1080, 1920))
        pictures = [file.read_text() for file in (first.picture, first.dark, first.light, second.picture)]
        self.assertEqual(pictures, ["1", "2", "3", "4"])
        colors = [call.args[2] for call in self.camera.ask.call_args_list if isinstance(call.args[2], str)]
        self.assertEqual(colors, ["#000000", "#FFFFFF", ""] * 2)

    def test_moment_without_text_needs_one_photo(self) -> None:
        first, _ = self.draw()
        self.assertEqual(self.camera.photograph.call_count, 2)
        self.assertEqual((first.texts, first.dark, first.light), ((), first.picture, first.picture))

    def test_text_counts_as_bold_from_the_weight_of_a_bold_font(self) -> None:
        for weight, bold in ((400, False), (600, False), (700, True), (900, True)):
            box = TextBox("/0", "A", 0, 0, 9, 9, size=20, weight=weight)
            self.assertEqual(text_frames.shown_text(box).bold, bold)


if __name__ == "__main__":
    unittest.main()
