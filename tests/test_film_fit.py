import unittest

from reelskit.delivery.profiles import PLATFORMS, VERTICAL
from reelskit.film.fit import fitting_size, free_width
from reelskit.film.layout import TextBlock, line_widths
from reelskit.film.spec import FilmSpec
from reelskit.schema import SpecError
from reelskit.standards import MIN_FIT_TEXT_SIZE, SAFE_MARGIN
from support import scene

EVERY = PLATFORMS["all"]


def film(**values: object) -> FilmSpec:
    return FilmSpec.from_dict(
        {
            "duration_s": 4,
            "size": [1080, 1920],
            "background": "#000000",
            "font": "missing.ttf",
            "scenes": [scene(**values)],
        }
    )


class FitTests(unittest.TestCase):
    def test_free_width_leaves_the_margins(self) -> None:
        zones = EVERY.zones_for(VERTICAL)
        self.assertEqual(free_width("center", EVERY, VERTICAL), 1080 - 2 * max(zones.left, zones.right))
        self.assertLessEqual(free_width("left", EVERY, VERTICAL), 1080 - 2 * SAFE_MARGIN)

    def test_long_text_gets_the_largest_size_that_fits(self) -> None:
        block = TextBlock(text="A rather long title", size=120)
        size = fitting_size(block, None, EVERY, VERTICAL)
        limit = free_width("center", EVERY, VERTICAL)
        self.assertLess(size, 120)
        self.assertLessEqual(max(line_widths(TextBlock(text=block.text, size=size), None)), limit)
        self.assertGreater(max(line_widths(TextBlock(text=block.text, size=size + 1), None)), limit)

    def test_short_text_keeps_its_size(self) -> None:
        self.assertEqual(film(text="Hi", size=90, fit=True).scenes[0].size, 90)

    def test_only_a_text_with_fit_shrinks(self) -> None:
        self.assertEqual(film(text="A rather long title", size=120).scenes[0].size, 120)
        self.assertLess(film(text="A rather long title", size=120, fit=True).scenes[0].size, 120)

    def test_one_of_several_texts_can_shrink(self) -> None:
        texts = [{"text": "A rather long title", "size": 120, "fit": True}, {"text": "Hi", "y": 200}]
        first, second = film(text="", texts=texts).scenes[0].texts
        self.assertLess(first.size, 120)
        self.assertEqual(second.size, 96)

    def test_text_below_the_smallest_readable_size_is_an_error(self) -> None:
        with self.assertRaises(SpecError) as caught:
            film(text="word " * 40, size=120, fit=True)
        self.assertIn(f"below the smallest readable {MIN_FIT_TEXT_SIZE} px", caught.exception.problems[0])


if __name__ == "__main__":
    unittest.main()
