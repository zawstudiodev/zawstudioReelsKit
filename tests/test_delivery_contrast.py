import unittest
from collections.abc import Callable
from typing import Any

from reelskit.delivery.contrast import Color, Picture, Reading, Text, luminance, measure, needed_contrast, ratio
from reelskit.standards import (
    CONTRAST_STEP_S,
    LARGE_BOLD_TEXT_SIZE,
    LARGE_TEXT_SIZE,
    MIN_CONTRAST,
    MIN_LARGE_CONTRAST,
)

WHITE, BLACK, GRAY = (255, 255, 255), (0, 0, 0), (119, 119, 119)
WIDTH, HEIGHT, SIZE = 240, 60, 40
BOX = (20, 10, 220, 50)

type Shade = Callable[[int, int], Color]


def ink(x: int, y: int) -> bool:
    """Say which pixels are letters: bars of 8 px with gaps of 12 px in the box of the text."""
    return 20 <= x < 220 and 10 <= y < 50 and x % 20 < 8


def picture(background: Shade, letters: Color = WHITE, visible: float = 1) -> Picture:
    """Draw the text in its own color, in white and in black, as the engines do."""

    def draw(color: Color) -> bytes:
        pixels = bytearray()
        for y in range(HEIGHT):
            for x in range(WIDTH):
                share = visible if ink(x, y) else 0
                pair = zip(color, background(x, y), strict=True)
                pixels += bytes(round(own * share + below * (1 - share)) for own, below in pair)
        return bytes(pixels)

    return Picture(WIDTH, draw(letters), draw(WHITE), draw(BLACK))


def read(background: Shade, letters: Color = WHITE, visible: float = 1) -> Reading:
    reading = measure(picture(background, letters, visible), BOX, SIZE, 1.5)
    assert reading is not None
    return reading


def reading(time: float, contrast: float = 10, **changes: Any) -> Reading:
    values: dict[str, Any] = {"letters": WHITE, "background": BLACK, "strength": 1, "darkest": 0, "lightest": 0}
    return Reading(time, contrast, **(values | changes))


def text(*readings: Reading, needed: float = MIN_LARGE_CONTRAST) -> Text:
    return Text("scene 1", "Order today", needed, "box behind it", readings)


class RatioTests(unittest.TestCase):
    def test_ratio_agrees_with_the_examples_of_wcag(self) -> None:
        self.assertAlmostEqual(ratio(luminance(WHITE), luminance(BLACK)), 21)
        self.assertEqual(ratio(luminance(BLACK), luminance(BLACK)), 1)
        self.assertLess(ratio(luminance(WHITE), luminance(GRAY)), MIN_CONTRAST)
        self.assertGreater(ratio(luminance((118, 118, 118)), luminance(WHITE)), MIN_CONTRAST)

    def test_large_text_needs_less_and_bold_text_is_large_earlier(self) -> None:
        for size, bold, needed in (
            (LARGE_TEXT_SIZE, False, MIN_LARGE_CONTRAST),
            (LARGE_TEXT_SIZE - 1, False, MIN_CONTRAST),
            (LARGE_BOLD_TEXT_SIZE, True, MIN_LARGE_CONTRAST),
            (LARGE_BOLD_TEXT_SIZE - 1, True, MIN_CONTRAST),
        ):
            with self.subTest(size=size, bold=bold):
                self.assertEqual(needed_contrast(size, bold=bold), needed)


class MeasureTests(unittest.TestCase):
    def test_real_colors_of_the_letters_and_the_background_are_compared(self) -> None:
        found = read(lambda *_: (20, 40, 60), (250, 240, 230))
        self.assertEqual((found.letters, found.background, found.time), ((250, 240, 230), (20, 40, 60), 1.5))
        self.assertAlmostEqual(found.contrast, ratio(luminance((250, 240, 230)), luminance((20, 40, 60))))

    def test_one_light_part_of_the_picture_decides(self) -> None:
        found = read(lambda x, _: (240, 240, 240) if 120 <= x < 160 else (10, 10, 10))
        self.assertEqual(found.background, (240, 240, 240))
        self.assertLess(found.contrast, 1.2)
        self.assertLess(found.darkest, 0.01)
        self.assertGreater(found.lightest, 0.8)

    def test_light_picture_outside_the_text_does_not_count(self) -> None:
        plate = read(lambda x, y: BLACK if 10 <= x < 230 and 5 <= y < 55 else WHITE)
        self.assertAlmostEqual(plate.contrast, 21)

    def test_transparent_text_is_measured_as_it_looks(self) -> None:
        found = read(lambda *_: BLACK, visible=0.4)
        self.assertEqual(found.letters, (102, 102, 102))
        self.assertAlmostEqual(found.strength, 0.4, places=2)

    def test_letters_in_the_color_of_the_background_are_still_found(self) -> None:
        self.assertEqual(read(lambda *_: WHITE).contrast, 1)

    def test_covered_text_has_no_reading(self) -> None:
        self.assertIsNone(measure(picture(lambda *_: BLACK, visible=0), BOX, SIZE, 0))

    def test_box_outside_the_picture_has_no_reading(self) -> None:
        shown = picture(lambda *_: BLACK)
        for box in ((-300, 10, -50, 50), (20, 70, 220, 90), (300, 10, 400, 50)):
            with self.subTest(box=box):
                self.assertIsNone(measure(shown, box, SIZE, 0))
        self.assertIsNotNone(measure(shown, (-50, -50, 900, 900), SIZE, 0))


class WorstMomentTests(unittest.TestCase):
    def test_lowest_contrast_that_lasts_is_reported(self) -> None:
        times = [index * CONTRAST_STEP_S for index in range(6)]
        shown = [reading(time, contrast) for time, contrast in zip(times, (9, 1.1, 9, 2.5, 2, 9), strict=True)]
        self.assertEqual(text(*shown).worst, shown[3])
        self.assertFalse(text(*shown).passes)

    def test_moments_of_a_fade_are_left_out(self) -> None:
        shown = [reading(0, 1.1, strength=0.1), reading(0.25, 1.5, strength=0.5), reading(0.5, 9), reading(0.75, 8)]
        self.assertEqual(text(*shown).worst.contrast, 9)

    def test_readings_with_a_pause_between_them_are_no_pair(self) -> None:
        shown = [reading(0, 2), reading(5, 2.5), reading(5.25, 7)]
        self.assertEqual(text(*shown).worst.contrast, 7)

    def test_text_with_one_reading_is_judged_by_it(self) -> None:
        self.assertFalse(text(reading(1, 2.99)).passes)
        self.assertTrue(text(reading(1, 3)).passes)


class AdviceTests(unittest.TestCase):
    def test_white_or_black_is_offered_only_when_it_is_enough_all_the_time(self) -> None:
        for darkest, lightest, expected in ((0, 0.05, "#FFFFFF"), (0.5, 0.9, "#000000"), (0, 0.9, None)):
            shown = [reading(0, darkest=darkest, lightest=darkest), reading(1, darkest=lightest, lightest=lightest)]
            better = text(*shown).better_color()
            with self.subTest(expected=expected):
                self.assertEqual(better[0] if better else None, expected)

    def test_plate_gets_the_tone_that_fits_the_letters(self) -> None:
        for letters, tone in ((WHITE, "dark"), ((255, 214, 0), "dark"), (BLACK, "light"), ((37, 99, 235), "light")):
            with self.subTest(letters=letters):
                self.assertEqual(text(reading(0, letters=letters)).tone, tone)

    def test_long_text_is_shortened_in_messages(self) -> None:
        self.assertEqual(str(text(reading(0))), 'scene 1 "Order today"')
        long = Text("scene 1", "word " * 20, 3, "", (reading(0),))
        self.assertEqual(str(long), f'scene 1 "{"word " * 7}word..."')


if __name__ == "__main__":
    unittest.main()
