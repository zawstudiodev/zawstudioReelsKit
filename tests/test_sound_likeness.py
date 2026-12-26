import importlib.util
import unittest
from typing import Any

HAS_SOUND = all(importlib.util.find_spec(name) for name in ("numpy", "scipy"))

if HAS_SOUND:
    import numpy as np

    from reelskit.sound.beats import RATE
    from reelskit.sound.likeness import RANGE_DB, STEP_S, UNKNOWN_DB, between, notes


def tones(*hertz: float, seconds: float = 2) -> Any:
    """Return tones that follow each other."""
    time = np.arange(round(seconds * RATE)) / RATE
    return np.concatenate([np.sin(2 * np.pi * tone * time) for tone in hertz])


@unittest.skipUnless(HAS_SOUND, "numpy and scipy are not installed")
class LikenessTests(unittest.TestCase):
    def test_every_tone_is_loudest_at_its_own_note(self) -> None:
        levels = notes(tones(220, 440, 1760))
        for second, note in ((1, 24), (3, 36), (5, 60)):
            with self.subTest(second=second):
                self.assertEqual(int(np.argmax(levels[round(second / STEP_S)])), note)
        self.assertAlmostEqual(float(levels.max()), RANGE_DB, delta=0.1)
        self.assertFalse(notes(np.zeros(RATE)).any())

    def test_same_notes_are_alike_and_other_notes_are_not(self) -> None:
        levels = notes(tones(220, 330, 220, 330, 550))
        same, swapped, other = between(levels, np.array([6.0, 2.0, 8.0]), np.array([2.0, 6.0, 2.0]), 1)
        self.assertLess(same, 1)
        self.assertEqual(same, swapped)
        self.assertGreater(other, 10)

    def test_time_outside_of_the_track_counts_as_unknown(self) -> None:
        levels = notes(tones(220, seconds=6))
        middle, start, end = between(levels, np.array([4.0, 3.0, 6.0]), np.array([2.0, 0.0, 3.0]), 1)
        self.assertLess(middle, 0.1)
        for edge in (start, end):
            self.assertGreater(edge, UNKNOWN_DB / 2 - 0.1)
            self.assertLess(edge, UNKNOWN_DB)


if __name__ == "__main__":
    unittest.main()
