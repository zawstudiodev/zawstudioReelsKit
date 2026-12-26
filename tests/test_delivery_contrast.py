import unittest
from collections.abc import Callable
from dataclasses import replace

from reelskit.delivery.contrast import Color, Contrast, contrast_ratio, hex_color, measure
from reelskit.delivery.text_frame import Pixels, ShownText

WHITE, BLACK, GRAY = (255, 255, 255), (0, 0, 0), (119, 119, 119)
WIDTH, HEIGHT = 240, 60
STROKE = (0, 90, 255, 255, 255, 90, 0, 0, 0, 0, 0, 0)
TEXT = ShownText("mmm", 24, 10, 216, 50, 40)
SMOOTH = (0, 0, 0)
LCD = (-1, 0, 1)

type Paint = Callable[[int], Color]


def mix(letter: int, below: int, cover: int) -> int:
    return round(below + (letter - below) * cover / 255)


def strokes(letters: Paint, beside: Paint, shift: tuple[int, int, int] = SMOOTH, strongest: int = 255) -> Pixels:
    """Draw upright strokes with soft edges. ``shift`` moves the edge in the red, green and blue part of a pixel."""
    colors, covers = bytearray(), bytearray()
    for x in range(WIDTH):
        own = [STROKE[(x + step) % len(STROKE)] * strongest // 255 if 24 <= x < 216 else 0 for step in shift]
        colors += bytes(map(mix, letters(x), beside(x), own, strict=True))
        covers += bytes(own)
    return Pixels(WIDTH, HEIGHT, bytes(colors) * HEIGHT + bytes(covers) * HEIGHT)


def plain(color: Color) -> Paint:
    return lambda x: color


class ContrastTests(unittest.TestCase):
    def ratio(self, pixels: Pixels, text: ShownText = TEXT) -> float:
        found = measure(pixels, text)
        assert found is not None
        return found.ratio

    def test_ratio_follows_the_formula_of_wcag(self) -> None:
        self.assertEqual(contrast_ratio(WHITE, BLACK), 21)
        self.assertEqual(contrast_ratio(GRAY, GRAY), 1)
        self.assertAlmostEqual(contrast_ratio(GRAY, WHITE), 4.48, places=2)
        self.assertEqual(contrast_ratio(WHITE, GRAY), contrast_ratio(GRAY, WHITE))

    def test_value_below_a_limit_is_not_rounded_up_to_it(self) -> None:
        self.assertEqual(str(Contrast(4.499, WHITE, BLACK)), "4.4:1")
        self.assertEqual(str(Contrast(21, WHITE, BLACK)), "21.0:1")
        self.assertEqual(hex_color((36, 71, 230)), "#2447E6")

    def test_letters_are_compared_with_the_pixels_beside_them(self) -> None:
        for letters, beside in ((WHITE, BLACK), (GRAY, WHITE), ((106, 124, 240), (36, 71, 230))):
            for shift in (SMOOTH, LCD):
                with self.subTest(letters=letters, beside=beside, shift=shift):
                    pixels = strokes(plain(letters), plain(beside), shift)
                    self.assertAlmostEqual(self.ratio(pixels), contrast_ratio(letters, beside), delta=0.05)

    def test_colors_of_a_faded_text_are_those_on_the_screen(self) -> None:
        found = measure(strokes(plain(WHITE), plain(BLACK), strongest=128), TEXT)
        assert found is not None
        self.assertEqual((found.letters, found.beside), ((128, 128, 128), BLACK))

    def test_weakest_letter_decides(self) -> None:
        photo = strokes(plain(WHITE), lambda x: (230, 230, 230) if x >= 160 else BLACK)
        self.assertAlmostEqual(self.ratio(photo), contrast_ratio(WHITE, (230, 230, 230)), delta=0.05)

    def test_single_pixels_of_a_photo_do_not_decide(self) -> None:
        pixels = strokes(plain(WHITE), plain(BLACK))
        noisy = bytearray(pixels.data)
        for x in range(30, WIDTH, 60):
            noisy[(20 * WIDTH + x) * 3 : (20 * WIDTH + x + 12) * 3] = bytes(WHITE) * 12
        self.assertEqual(self.ratio(replace(pixels, data=bytes(noisy))), 21)

    def test_text_that_cannot_be_seen_has_no_contrast(self) -> None:
        nearly_clear = strokes(plain(WHITE), plain(BLACK), strongest=20)
        beside_the_frame = replace(TEXT, left=WIDTH + 50, right=WIDTH + 90)
        for pixels, text in ((nearly_clear, TEXT), (strokes(plain(WHITE), plain(BLACK)), beside_the_frame)):
            self.assertIsNone(measure(pixels, text))


if __name__ == "__main__":
    unittest.main()
