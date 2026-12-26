import importlib.util
import itertools
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

HAS_NUMPY = importlib.util.find_spec("numpy") is not None

if HAS_NUMPY:
    import numpy as np

    from reelskit.sound import envelopes
    from reelskit.sound.beats import RATE
    from reelskit.sound.envelopes import find_envelopes, measure, silence


def tone(hertz: float, seconds: float, volume: float = 0.3) -> Any:
    return volume * np.sin(2 * np.pi * hertz * np.arange(round(seconds * RATE)) / RATE)


@unittest.skipUnless(HAS_NUMPY, "numpy is not installed")
class EnvelopeTests(unittest.TestCase):
    def test_each_range_follows_only_its_own_part_of_the_sound(self) -> None:
        curves = find_envelopes(np.concatenate([tone(hertz, 1) for hertz in (80, 800, 8000)]))
        self.assertEqual({name: len(values) for name, values in curves.items()}, dict.fromkeys(silence(), 300))
        middles = {name: [values[step] for step in (50, 150, 250)] for name, values in curves.items()}
        for name, loud in (("bass", 0), ("middle", 1), ("high", 2)):
            for part, value in enumerate(middles[name]):
                with self.subTest(range=name, part=part):
                    self.assertAlmostEqual(value, float(part == loud), delta=0.05)
        for value in middles["level"]:
            self.assertAlmostEqual(value, 1, delta=0.03)

    def test_steady_sound_does_not_shake(self) -> None:
        for name, hertz in (("bass", 50), ("middle", 440), ("high", 6000)):
            with self.subTest(range=name):
                steady = find_envelopes(tone(hertz, 1))[name][10:90]
                self.assertLess(max(steady) - min(steady), 0.02)

    def test_value_rises_at_once_and_falls_slowly(self) -> None:
        silent = np.zeros(RATE // 2)
        bass = find_envelopes(np.concatenate([silent, tone(80, 0.5), silent, silent]))["bass"]
        self.assertLess(bass[44], 0.02)
        self.assertGreater(bass[54], 0.9)
        falling = bass[104:]
        self.assertTrue(all(late <= early for early, late in itertools.pairwise(falling)))
        self.assertAlmostEqual(bass[117], 0.37, delta=0.1)
        self.assertLess(bass[199], 0.02)

    def test_loudness_of_the_whole_sound_does_not_change_the_values(self) -> None:
        sound = np.concatenate([tone(80, 0.5), tone(80, 0.5, 0.1), tone(2000, 0.5, 0.2)])
        self.assertEqual(find_envelopes(sound), find_envelopes(sound / 8))

    def test_almost_empty_range_stays_low(self) -> None:
        curves = find_envelopes(tone(80, 1) + tone(8000, 1, 0.0003))
        self.assertEqual(max(curves["bass"]), 1)
        self.assertLess(max(curves["high"]), 0.2)

    def test_hit_is_strongest_at_its_start_and_fades(self) -> None:
        sound = np.zeros(2 * RATE)
        for start, volume in ((0.5, 0.8), (1.5, 0.4)):
            sound[round(start * RATE) :][: RATE // 10] = tone(200, 0.1, volume)
        hit = find_envelopes(sound)["hit"]
        self.assertEqual((hit[49], hit[50]), (0, 1))
        self.assertAlmostEqual(hit[65], 0.37, delta=0.02)
        self.assertLess(hit[149], 0.01)
        self.assertAlmostEqual(hit[150], 0.5, delta=0.03)

    def test_silent_sound_gives_zeros(self) -> None:
        for name, sound in (("silent", np.zeros(RATE)), ("too quiet to hear", tone(300, 1, 0.0005))):
            with self.subTest(name):
                self.assertEqual(find_envelopes(sound), silence())

    def test_values_cover_the_whole_film(self) -> None:
        for name, seconds in (("short", 0.5), ("long", 3)):
            with self.subTest(name), mock.patch.object(envelopes, "read_mono", return_value=tone(80, seconds)):
                bass = measure(Path("score.wav"), 2)["bass"]
                self.assertEqual(len(bass), 201)
                self.assertEqual(bass[-1] > 0.9, name == "long")
