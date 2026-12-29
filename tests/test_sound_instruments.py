from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path
from typing import TYPE_CHECKING

HAS_PACKAGES = all(importlib.util.find_spec(name) is not None for name in ("numpy", "scipy"))

if TYPE_CHECKING or HAS_PACKAGES:
    import numpy as np

    from reelskit.sound import instruments, processing
    from reelskit.sound.mix import write_wav
    from reelskit.sound.synth import SR


def _period_pitch(sound: np.ndarray) -> float:
    """Return the pitch from the delay at which the sound is most like itself."""
    part = sound[:8192] - sound[:8192].mean()
    alike = np.correlate(part, part, "full")[len(part) - 1 :]
    low, high = SR // 1000, SR // 80
    return float(SR / (low + np.argmax(alike[low:high])))


def _pitch(sound: np.ndarray) -> float:
    spectrum = np.abs(np.fft.rfft(sound, 1 << 19))
    return float(np.argmax(spectrum) * SR / (1 << 19))


@unittest.skipUnless(HAS_PACKAGES, "numpy and scipy are not installed")
class InstrumentTests(unittest.TestCase):
    def assert_sound(self, sound: np.ndarray, seconds: float) -> None:
        self.assertEqual(len(sound), int(seconds * SR))
        self.assertTrue(np.isfinite(sound).all())
        self.assertTrue(0.1 < np.abs(sound).max() <= 1.0, np.abs(sound).max())
        self.assertLess(np.abs(sound[-1]).max(), 0.02)

    def test_every_instrument_has_its_length_a_safe_level_and_only_numbers(self) -> None:
        names = ("fm_bell", "piano", "string", "warm_bass", "choir")
        for name in names:
            for note in (36, 60, 96):
                with self.subTest(name, note=note):
                    self.assert_sound(getattr(instruments, name)(note, 0.7), 0.7)

    def test_pitched_instruments_play_the_note(self) -> None:
        for name in ("piano", "string", "warm_bass"):
            with self.subTest(name):
                self.assertAlmostEqual(_period_pitch(getattr(instruments, name)(57, 1.0)), 220, delta=3)

    def test_each_drum_has_variants_that_stay_the_same(self) -> None:
        for name in instruments.DRUMS:
            with self.subTest(name):
                first, second = instruments.drum(name, 1), instruments.drum(name, 2)
                self.assert_sound(first, len(first) / SR)
                self.assertTrue(0.05 < len(first) / SR < 1.5)
                self.assertNotEqual(first.tobytes(), second.tobytes())
                self.assertEqual(first.tobytes(), instruments.drum(name, 1).tobytes())

    def test_an_unknown_drum_names_the_set(self) -> None:
        with self.assertRaisesRegex(ValueError, "kick, snare"):
            instruments.drum("cowbell")

    def test_the_sampler_plays_a_wav_file_at_another_pitch(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            tone = 0.5 * np.sin(2 * np.pi * 440 * np.arange(SR) / SR)
            path = write_wav(Path(directory) / "tone.wav", tone)
            same = instruments.sampler(path, 60)
            octave = instruments.sampler(path, 72)
            cut = instruments.sampler(path, 48, duration=0.25)
        self.assertEqual((len(same), len(octave), len(cut)), (SR, SR // 2, SR // 4))
        self.assertAlmostEqual(_pitch(same[:, 0]), 440, delta=1)
        self.assertAlmostEqual(_pitch(octave[:, 0]), 880, delta=2)
        self.assertAlmostEqual(float(np.abs(same).max()), 0.5, delta=0.01)
        self.assertTrue(np.isfinite(octave).all())

    def test_the_sampler_says_when_a_file_is_not_a_wav(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "broken.wav"
            path.write_bytes(b"not a wave file")
            with self.assertRaisesRegex(ValueError, "cannot read broken.wav"):
                instruments.sampler(path, 60)


@unittest.skipUnless(HAS_PACKAGES, "numpy and scipy are not installed")
class ProcessingTests(unittest.TestCase):
    def sounds(self) -> list[np.ndarray]:
        mono = instruments.piano(60, 0.5)
        return [mono, np.stack([mono, mono * 0.5], axis=1)]

    def test_every_effect_keeps_the_shape_a_safe_level_and_only_numbers(self) -> None:
        for sound in self.sounds():
            made = {
                "filter_sweep": processing.filter_sweep(sound, 200, 8000),
                "chorus": processing.chorus(sound),
                "distortion": processing.distortion(sound, 4),
                "reverse": processing.reverse(sound),
            }
            for name, result in made.items():
                with self.subTest(name, channels=sound.ndim):
                    self.assertEqual(result.shape, sound.shape)
                    self.assertTrue(np.isfinite(result).all())
                    self.assertTrue(0.05 < np.abs(result).max() <= 1.2, np.abs(result).max())
                    self.assertNotEqual(result.tobytes(), sound.tobytes())

    def test_stutter_repeats_a_piece_and_makes_the_sound_longer(self) -> None:
        for sound in self.sounds():
            result = processing.stutter(sound, piece=0.05, repeats=3, at=0.1)
            piece = int(0.05 * SR)
            self.assertEqual(len(result), len(sound) + 2 * piece)
            self.assertTrue(np.isfinite(result).all())
            np.testing.assert_array_equal(result[int(0.1 * SR) :][:piece], result[int(0.1 * SR) + piece :][:piece])

    def test_impossible_settings_are_refused(self) -> None:
        sound = self.sounds()[0]
        with self.assertRaises(ValueError):
            processing.filter_sweep(sound, 0, 100)
        with self.assertRaises(ValueError):
            processing.distortion(sound, 0)
        with self.assertRaises(ValueError):
            processing.stutter(sound, at=2)
        with self.assertRaises(ValueError):
            processing.stutter(sound, repeats=0)
