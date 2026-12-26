import unittest
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.delivery.contrast import Contrast
from reelskit.delivery.text_frame import ShownText, TextFrame
from reelskit.project import cover_check
from reelskit.project.cover_check import MAX_MESSAGES, Cover, examine, problems
from reelskit.standards import LAYOUT_SIZE

PICTURE = Path("cover.png")
TITLE = ShownText("Order today", 200, 800, 880, 920, 100)
GOOD = Contrast(21, (255, 255, 255), (0, 0, 0))


def cover(*texts: ShownText, contrasts: Sequence[Contrast | None] = (), edge_width: float | None = 5) -> Cover:
    frame = TextFrame(PICTURE, PICTURE, PICTURE, *LAYOUT_SIZE, texts)
    return Cover(1.5, frame, tuple(contrasts) or (GOOD,) * len(texts), edge_width)


def weak(ratio: float) -> Contrast:
    return Contrast(ratio, (255, 255, 255), (119, 119, 119))


class ProblemTests(unittest.TestCase):
    def test_cover_without_a_problem_gives_no_message(self) -> None:
        small = replace(TITLE, size=30, top=1000, bottom=1030)
        for good in (cover(TITLE), cover(TITLE, small), cover(), cover(edge_width=None)):
            self.assertEqual(problems(good), [])

    def test_text_beside_the_middle_part_is_cut(self) -> None:
        cases: tuple[tuple[dict[str, Any], str | None], ...] = (
            ({"top": 240}, None),
            ({"top": 236}, None),
            ({"top": 150}, "by 90 px at the top, the grid shows only y 240 to 1680 px"),
            ({"bottom": 1800}, "by 120 px at the bottom, the grid shows only y 240 to 1680 px"),
            ({"left": -50}, "by 50 px at the left, the grid shows only x 0 to 1080 px"),
            ({"right": 1100}, "by 20 px at the right, the grid shows only x 0 to 1080 px"),
        )
        for change, message in cases:
            with self.subTest(change):
                expected = [f'a 3:4 profile grid cuts the text "Order today" {message}'] if message else []
                self.assertEqual(problems(cover(replace(TITLE, **change))), expected)

    def test_one_readable_text_is_enough_for_a_tile(self) -> None:
        small = replace(TITLE, text="Details", size=60)
        self.assertEqual(problems(cover(replace(TITLE, size=82.5), small)), [])
        message = (
            'no text can be read in a profile grid, its largest text "Order today" is 80 px, a small tile needs 83 px'
        )
        self.assertEqual(problems(cover(replace(TITLE, size=80), small)), [message])

    def test_text_needs_the_contrast_of_the_place_where_it_is_read(self) -> None:
        """A title is read in the small tile, where it is not large. A smaller text is read in the whole cover."""
        for size, ratio, needed in ((100, 4.4, "4.5"), (100, 4.5, None), (60, 3, None), (60, 2.9, "3"), (59, 3, "4.5")):
            with self.subTest(size=size, ratio=ratio):
                title = replace(TITLE, text="Title", top=1000, bottom=1100)
                found = problems(cover(title, replace(TITLE, size=size), contrasts=(GOOD, weak(ratio))))
                values = f"has a contrast of {ratio:.1f}:1, #FFFFFF on #777777, it needs {needed}:1"
                self.assertEqual(found, [f'the text "Order today" {values}'] if needed else [])

    def test_text_that_cannot_be_measured_is_not_reported(self) -> None:
        self.assertEqual(problems(cover(TITLE, contrasts=[None])), [])

    def test_soft_edges_are_reported(self) -> None:
        self.assertEqual(problems(cover(edge_width=10)), [])
        message = "the picture may be blurred, its edges are 13 px wide, a sharp picture stays below 10 px"
        self.assertEqual(problems(cover(edge_width=13.4)), [message])

    def test_many_texts_with_one_problem_are_summed_up(self) -> None:
        found = problems(cover(*[replace(TITLE, top=100)] * (MAX_MESSAGES + 4)))
        self.assertEqual(len(found), MAX_MESSAGES + 1)
        self.assertEqual(found[-1], "the same problem in more texts: 4")


class ExamineTests(unittest.TestCase):
    def test_pictures_are_read_only_for_a_cover_with_text(self) -> None:
        frame = cover(TITLE).frame
        with (
            mock.patch.object(cover_check, "edge_width", return_value=5.1),
            mock.patch.object(TextFrame, "pixels") as pixels,
            mock.patch.object(cover_check, "measure", return_value=GOOD),
        ):
            empty, full = examine(None, replace(frame, texts=())), examine(2, frame)
        self.assertEqual(pixels.call_count, 1)
        self.assertEqual((empty.name, empty.contrasts, empty.largest, empty.lowest), ("own cover", (), None, None))
        self.assertEqual((full.name, full.contrasts, full.edge_width), ("2 s", (GOOD,), 5.1))

    def test_largest_text_and_lowest_contrast_describe_a_cover(self) -> None:
        small, faint = replace(TITLE, size=40), weak(4)
        found = cover(small, TITLE, small, contrasts=(GOOD, faint, None))
        self.assertEqual((found.largest, found.lowest), (TITLE, faint))


if __name__ == "__main__":
    unittest.main()
