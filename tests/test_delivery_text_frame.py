import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from reelskit.delivery import text_frame
from reelskit.delivery.text_frame import ShownText, TextFrame, needed_contrast, screen_size, smallest_size
from reelskit.standards import LAYOUT_SIZE

WIDTH = LAYOUT_SIZE[0]
TEXT = ShownText("Order today", 130, 800, 950, 920, 96)


class TextFrameTests(unittest.TestCase):
    def test_long_text_is_cut_in_a_message(self) -> None:
        for text, quote in (
            ("Order\n  today", '"Order today"'),
            ("a" * 40, f'"{"a" * 40}"'),
            ("Three mistakes on every website you can fix today", '"Three mistakes on every website you can..."'),
        ):
            with self.subTest(text):
                self.assertEqual(replace(TEXT, text=text).quote, quote)

    def test_size_on_a_phone_decides_what_can_be_read(self) -> None:
        self.assertEqual(screen_size(60, WIDTH), 24)
        self.assertEqual(smallest_size(WIDTH), 27.5)
        self.assertEqual(smallest_size(WIDTH, 144), 82.5)

    def test_large_text_needs_less_contrast(self) -> None:
        for size, bold, screen, needed in (
            (59, False, 432, 4.5),
            (60, False, 432, 3),
            (46, True, 432, 4.5),
            (46.25, True, 432, 3),
            (179, False, 144, 4.5),
            (180, False, 144, 3),
        ):
            with self.subTest(size=size, bold=bold, screen=screen):
                self.assertEqual(needed_contrast(replace(TEXT, size=size, bold=bold), WIDTH, screen), needed)

    def test_letters_lie_below_the_picture(self) -> None:
        data = bytes(range(24))
        frame = TextFrame(Path("picture.png"), Path("dark.png"), Path("light.png"), 2, 2)
        with mock.patch.object(text_frame, "run_ffmpeg", return_value=data) as run:
            pixels = frame.pixels()
        files = [part for part in run.call_args.args if isinstance(part, Path)]
        self.assertEqual(files, [frame.picture, frame.dark, frame.light])
        self.assertEqual((pixels.row(1, 0, 2), pixels.row(0, 1, 2)), (data[6:12], data[3:6]))
        self.assertEqual((pixels.letters(0, 0, 2), pixels.letters(1, 1, 2)), (data[12:18], data[21:24]))


if __name__ == "__main__":
    unittest.main()
