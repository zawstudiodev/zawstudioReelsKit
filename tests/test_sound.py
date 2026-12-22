import importlib.util
import unittest

HAS_SOUND = all(importlib.util.find_spec(name) for name in ("numpy", "scipy"))

if HAS_SOUND:
    import numpy as np

    from reelskit.sound import mix, synth


@unittest.skipUnless(HAS_SOUND, "numpy and scipy are not installed")
class SoundTests(unittest.TestCase):
    def test_loudness_of_a_reference_sine(self) -> None:
        sine = synth.stereo(np.sin(2 * np.pi * 997 * synth.timebase(3)))
        sine *= 10 ** (-20 / 20) / np.abs(sine).max()
        self.assertAlmostEqual(mix.loudness(sine), -20, delta=0.2)

    def test_limiter_respects_the_ceiling(self) -> None:
        loud = synth.stereo(synth.kick(0.5, 3) * 4)
        self.assertLessEqual(np.abs(mix.limit(loud, -2)).max(), 10 ** (-2 / 20) * 1.01)

    def test_master_reaches_the_target(self) -> None:
        rng = np.random.default_rng(1)
        bus = mix.Bus(3)
        for beat in range(6):
            bus.add(synth.kick(), beat * 0.5)
            bus.add(synth.supersaw([53, 60, 65], 0.4, rng), beat * 0.5, 0.4)
        mastered = mix.master(bus.data)
        self.assertTrue(np.isfinite(mastered).all())
        self.assertAlmostEqual(mix.loudness(mastered), -14, delta=0.5)

    def test_bus_drops_sound_outside_the_track(self) -> None:
        bus = mix.Bus(0.1)
        bus.add(np.ones(synth.SR), -0.5)
        bus.add(np.ones(100), 5)
        self.assertEqual(len(bus.data), int(0.1 * synth.SR))


if __name__ == "__main__":
    unittest.main()
