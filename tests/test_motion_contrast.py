from __future__ import annotations

import subprocess
import unittest
from collections.abc import Callable
from dataclasses import asdict
from functools import partial
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.delivery.contrast import Text
from reelskit.motion import contrast
from reelskit.motion.camera import MotionError
from reelskit.motion.safe_area import TextBox
from reelskit.motion.spec import MotionSpec

WIDTH, HEIGHT = 1080, 300
BRIGHTNESS = {"": 255, "#FFFFFF": 255, "#000000": 0}

type Show = Callable[[float], list[TextBox]]


def text_box(text: str = "Order today", element: str = "/0", **changes: Any) -> TextBox:
    place: dict[str, Any] = {"left": 100, "top": 100, "right": 900, "bottom": 200, "scene": "section.offer", "size": 80}
    return TextBox(element, text, **(place | changes))


class Page:
    """Film page with white letters. Its photos are raw pixels, so no browser and no ffmpeg is needed."""

    def __init__(self, show: Show, background: Callable[[float], int], unread: bool = False) -> None:
        self.show, self.background, self.unread, self.color = show, background, unread, ""

    def ask(self, time: float, _: str, given: float | str) -> dict[str, Any] | None:
        if isinstance(given, str):
            self.color = given
            return None
        return {"boxes": [asdict(box) for box in self.show(time)], "unread": self.unread}

    def photograph(self, time: float) -> bytes:
        rows = [bytes([self.background(time)] * 3) * WIDTH] * HEIGHT
        for box in self.show(time):
            row = bytearray(rows[0])
            for x in range(int(box.left), int(box.right), 40):
                row[x * 3 : (x + 20) * 3] = bytes([BRIGHTNESS[self.color]] * 3) * 20
            top, bottom = int(box.top), int(box.bottom)
            rows[top:bottom] = [bytes(row)] * (bottom - top)
        return b"".join(rows)


def measure(show: Show, background: Callable[[float], int] = lambda _: 0, **changes: Any) -> list[Any]:
    page = Page(show, background, **changes)
    spec = MotionSpec("film/index.html", 2, width=WIDTH, height=HEIGHT)
    raw = mock.patch("subprocess.run", side_effect=lambda command, **given: done(command, given["input"]))
    survey = mock.patch.object(contrast, "survey", side_effect=lambda _, __, inspect, times: inspect(page))
    with raw, survey:
        return list(contrast.measure_texts(spec, Path()))


def done(command: list[str], output: bytes, code: int = 0) -> subprocess.CompletedProcess[bytes]:
    return subprocess.CompletedProcess(command, code, output, b"broken picture")


def alternate(boxes: list[TextBox], time: float) -> list[TextBox]:
    return [boxes[int(time)]]


def names(texts: list[Text]) -> list[str]:
    return [str(text) for text in texts]


class MeasureTextsTests(unittest.TestCase):
    def test_picture_that_turns_light_is_found_with_its_time(self) -> None:
        texts, unseen, unread = measure(lambda _: [text_box()], lambda time: 240 if time >= 1 else 20)
        self.assertEqual((names(texts), unseen, unread), (['section.offer "Order today"'], [], False))
        self.assertEqual((texts[0].worst.time, texts[0].worst.background), (1, (240, 240, 240)))
        self.assertFalse(texts[0].passes)
        self.assertEqual(texts[0].plate, "plate or a shadow behind it")

    def test_next_text_of_an_element_has_its_own_readings(self) -> None:
        shown = measure(lambda time: [text_box("First" if time < 1 else "Second")], lambda time: 240 if time < 1 else 0)
        self.assertEqual(names(shown[0]), ['section.offer "First"', 'section.offer "Second"'])
        self.assertEqual([text.passes for text in shown[0]], [False, True])

    def test_counter_is_one_text(self) -> None:
        texts = measure(lambda time: [text_box(f"{time * 100:g} orders"), text_box("Shop", "/1", top=220, bottom=290)])
        self.assertEqual(names(texts[0]), ['section.offer "0 orders"', 'section.offer "Shop"'])

    def test_largest_size_and_a_bold_font_decide_what_a_text_needs(self) -> None:
        for size, bold, needed in ((30, False, 4.5), (60, False, 4.5), (60, True, 3), (80, False, 3)):
            sizes = [text_box(size=size - share, bold=bold) for share in (10, 0)]
            with self.subTest(size=size, bold=bold):
                texts = measure(partial(alternate, sizes))
                self.assertEqual(texts[0][0].needed, needed)

    def test_covered_text_and_parts_that_no_script_reads_are_named(self) -> None:
        with mock.patch.dict(BRIGHTNESS, {"#FFFFFF": 0}):
            self.assertEqual(measure(lambda _: [text_box()], unread=True), [[], ['section.offer "Order today"'], True])

    def test_page_without_text_takes_no_photo(self) -> None:
        with mock.patch.object(Page, "photograph", side_effect=AssertionError):
            self.assertEqual(measure(lambda _: []), [[], [], False])

    def test_error_of_ffmpeg_is_reported(self) -> None:
        with (
            mock.patch("subprocess.run", return_value=done([], b"", 1)),
            self.assertRaisesRegex(MotionError, "ffmpeg failed: broken picture"),
        ):
            contrast._pixels([b""])


if __name__ == "__main__":
    unittest.main()
