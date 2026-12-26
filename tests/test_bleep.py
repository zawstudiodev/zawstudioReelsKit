import math
import re
import unittest
from typing import Any

from reelskit.sound.bleep import MOMENTS_PER_FILTER, bleep_level, closed, without
from reelskit.standards import BLEEP_BELOW_TARGET_DB, BLEEP_HZ, MASK_FADE_S, MASK_MARGIN_S

FILTER = re.compile(r"aeval=exprs='st\(0,([^;]*)\);([^']*)':c=same:enable='([^']*)'")


def played(filters: str, second: float, sample: float) -> float:
    """Work out what the filters make of one sample, with the meaning that ffmpeg gives to their functions."""
    names: dict[str, Any] = {"t": second, "ch": 0, "PI": math.pi, "sin": math.sin, "min": min}
    names["clip"] = lambda value, low, high: max(low, min(value, high))
    names["between"] = lambda value, low, high: low <= value <= high
    for hidden, sound, active in FILTER.findall(filters):
        if eval(active, names):
            part = eval(hidden, names)
            sample = eval(sound, names | {"val": lambda _, now=sample: now, "ld": lambda _, now=part: now})
    return sample


class ClosedTests(unittest.TestCase):
    def test_moments_get_a_margin_and_close_ones_become_one(self) -> None:
        near = 1.5 + 2 * MASK_MARGIN_S + MASK_FADE_S
        for times, expected in (
            ([], []),
            ([(1, 1.5)], [(1, 1.5)]),
            ([(near, 3), (1, 1.5)], [(1, 3)]),
            ([(1, 4), (2, 3)], [(1, 4)]),
            ([(1, 1.5), (2, 3)], [(1, 1.5), (2, 3)]),
            ([(2, 2), (3, 2)], []),
        ):
            with self.subTest(times=times):
                wide = [(start - MASK_MARGIN_S, end + MASK_MARGIN_S) for start, end in expected]
                self.assertEqual(closed(times), wide)


class FilterTests(unittest.TestCase):
    def test_nothing_to_hide_needs_no_filter(self) -> None:
        self.assertEqual(without([], 0.1), "")

    def test_word_and_its_margin_are_silent_and_the_rest_stays(self) -> None:
        filters = without([(1, 1.5)])
        first, last = 1 - MASK_MARGIN_S, 1.5 + MASK_MARGIN_S
        for second, expected in (
            (0, 0.5),
            (first - MASK_FADE_S, 0.5),
            (first - MASK_FADE_S / 2, 0.25),
            (first + 0.001, 0),
            (1, 0),
            (1.25, 0),
            (1.5, 0),
            (last - 0.001, 0),
            (last + MASK_FADE_S / 2, 0.25),
            (last + MASK_FADE_S, 0.5),
            (3, 0.5),
        ):
            with self.subTest(second=second):
                self.assertAlmostEqual(played(filters, second, 0.5), expected, places=6)

    def test_tone_replaces_the_word_with_its_own_height(self) -> None:
        filters, top = without([(1, 1.5)], 0.1), 1.25 + 1 / BLEEP_HZ / 4
        self.assertAlmostEqual(played(filters, top, 0.5), 0.1, places=4)
        self.assertAlmostEqual(played(filters, top, -0.5), 0.1, places=4)
        self.assertEqual(played(filters, 3 + 1 / BLEEP_HZ / 4, 0.5), 0.5)

    def test_every_one_of_many_moments_is_hidden_once(self) -> None:
        count = 2 * MOMENTS_PER_FILTER + 1
        filters = without([(float(number), number + 0.2) for number in range(1, count + 1)])
        self.assertEqual(len(FILTER.findall(filters)), 3)
        for number in range(1, count + 1):
            self.assertEqual((played(filters, number + 0.1, 0.5), played(filters, number + 0.6, 0.5)), (0, 0.5))

    def test_tone_is_quieter_than_the_film(self) -> None:
        for lufs in (-14, -23):
            self.assertAlmostEqual(20 * math.log10(bleep_level(lufs)), lufs - BLEEP_BELOW_TARGET_DB)


if __name__ == "__main__":
    unittest.main()
