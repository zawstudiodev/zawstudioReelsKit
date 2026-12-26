import importlib.util
import itertools
import unittest
from typing import Any

HAS_SOUND = all(importlib.util.find_spec(name) for name in ("numpy", "scipy"))

if HAS_SOUND:
    import numpy as np

    from reelskit.cli.fit import ALIKE_DB
    from reelskit.sound import mix, synth
    from reelskit.sound.beats import find_beats, halved
    from reelskit.sound.fit import CROSSFADE_S, CUT_FADE_S, SOFT_CROSSFADE_S, Plan, fit
    from reelskit.sound.synth import SR

CHORDS = ((57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62))
BAR_S = 2.0
RING_S = 1.5
LAST_CHORD_S = 11 * BAR_S


def song(bars: int) -> Any:
    """Return drums, a bass and four chords that repeat at 120 BPM. The last bar is one chord that rings out."""
    rng, bus = np.random.default_rng(1), mix.Bus(bars * BAR_S + RING_S)
    for bar, beat in itertools.product(range(bars - 1), range(4)):
        start, chord = bar * BAR_S + beat * 0.5, CHORDS[bar % 4]
        bus.add(synth.clap(rng) if beat % 2 else synth.kick(), start, 0.7)
        bus.add(synth.hat(rng), start + 0.25, 0.2)
        bus.add(synth.fm_bass(chord[0] - 12, 0.45), start, 0.5 if beat == 0 else 0.3)
        for note in chord:
            bus.add(synth.pluck(note + 12), start, 0.25)
    for note in CHORDS[0]:
        bus.add(synth.bell(note + 12, 3, 0.9), (bars - 1) * BAR_S, 0.4)
    return bus.data


def pad(seconds: float) -> Any:
    """Return slow chords without any hit."""
    time = np.arange(round(seconds * SR)) / SR
    sound = np.zeros(len(time))
    for number in range(int(seconds / 3.7) + 1):
        shape = np.clip(1 - np.abs(time - 3.7 * number - 2) / 3, 0, 1)
        for note in CHORDS[number % 4]:
            sound += 0.1 * shape * np.sin(2 * np.pi * synth.midi(note) * time)
    return np.stack([sound, sound], axis=1)


@unittest.skipUnless(HAS_SOUND, "numpy and scipy are not installed")
class SongTests(unittest.TestCase):
    song: Any

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.song = song(12)

    def assert_steady(self, sound: Any) -> None:
        """No beat is missing, doubled or late, also not at a join."""
        times = find_beats(halved(sound)).times
        for first, second in itertools.pairwise(times):
            self.assertAlmostEqual(second - first, 0.5, delta=0.03)

    def test_loop_repeats_whole_bars_with_the_same_chords(self) -> None:
        short = self.song[: 20 * SR]
        sound, plan = fit(short, 45, ending=False)
        self.assertEqual(sound.shape, (45 * SR, 2))
        self.assertTrue(plan.steady)
        self.assertEqual(plan.crossfade, CROSSFADE_S)
        self.assertLess(plan.difference, 2)
        for join in plan.joins:
            self.assertAlmostEqual((join.leave - join.enter) % (4 * BAR_S), 0, delta=0.03)
            self.assertAlmostEqual(join.leave / BAR_S, round(join.leave / BAR_S), delta=0.02)
        self.assert_steady(sound)

    def test_repeats_from_the_start_of_the_track_do_not_drift(self) -> None:
        sound, plan = fit(self.song[: 9 * SR], 45, ending=False)
        self.assertEqual((plan.enter, plan.times), (0, 5))
        self.assertAlmostEqual(plan.leave, 8, delta=0.001)
        self.assert_steady(sound)

    def test_short_music_fills_a_long_film(self) -> None:
        for size, seconds, ending in itertools.product((5.2, 8), (45, 77.8, 300), (False, True)):
            with self.subTest(size=size, seconds=seconds, ending=ending):
                sound, plan = fit(self.song[: round(size * SR)], seconds, ending)
                self.assertEqual(len(sound), round(seconds * SR))
                last = size if ending else plan.leave
                self.assertLessEqual(plan.end, last + 0.05)
                self.assertGreater(plan.end, plan.enter)
                self.assertGreater(plan.crossfade, 0)

    def test_file_that_ends_with_a_whole_bar_repeats_from_its_end(self) -> None:
        plan = fit(self.song[: 8 * SR], 45, ending=False)[1]
        self.assertAlmostEqual(plan.leave, 8, delta=0.03)
        self.assertAlmostEqual(plan.enter, 0, delta=0.03)
        self.assertLess(plan.difference, ALIKE_DB)

    def test_many_repeats_of_slightly_slower_music_stay_inside_the_part(self) -> None:
        slower = self.song[(np.arange(round(9.5 * SR)) * 0.979).astype(int)]
        plan = fit(slower, 302.46, ending=False)[1]
        self.assertAlmostEqual(plan.leave - plan.enter, 4 * BAR_S / 0.979, delta=0.002)
        self.assertLessEqual(plan.end, plan.leave + 0.05)

    def test_music_between_the_joins_is_the_music_of_the_track(self) -> None:
        sound, plan = fit(self.song[: 20 * SR], 45, ending=False)
        edges = [*plan.joins, None]
        self.assertGreaterEqual(len(plan.joins), 2)
        np.testing.assert_allclose(sound[: 10 * SR], self.song[: 10 * SR])
        for join, following in itertools.pairwise(edges):
            assert join is not None
            first, last = round(join.at * SR), round((following.at if following else 45) * SR) - SR // 10
            source = round(join.enter * SR)
            np.testing.assert_allclose(sound[first:last], self.song[source : source + last - first])

    def test_loop_of_a_long_enough_track_changes_nothing(self) -> None:
        sound, plan = fit(self.song, 12.5, ending=False)
        self.assertEqual(plan.joins, ())
        np.testing.assert_array_equal(sound, self.song[: round(12.5 * SR)])

    def test_ending_keeps_the_last_note_whole(self) -> None:
        for seconds, ahead in ((7.77, {True}), (15.3, {True}), (20, set()), (40, {False})):
            with self.subTest(seconds=seconds):
                sound, plan = fit(self.song, seconds, ending=True)
                self.assertEqual({join.enter > join.leave for join in plan.joins}, ahead)
                chord = round((LAST_CHORD_S + seconds - plan.end) * SR)
                same = len(sound) - chord - round(CUT_FADE_S * SR)
                self.assertGreater(same, SR * 0.75)
                np.testing.assert_allclose(sound[chord:][:same], self.song[round(LAST_CHORD_S * SR) :][:same])
                self.assertLess(np.abs(sound[-SR // 100 :]).max(), np.abs(sound[chord:]).max() / 10)
                self.assert_steady(sound[: chord + SR // 10])

    def test_music_starts_later_when_the_jump_removes_too_little(self) -> None:
        plans = {seconds: fit(self.song, seconds, ending=True)[1] for seconds in (15.3, 14, 20)}
        self.assertEqual(plans[15.3].start, 0)
        self.assertAlmostEqual(plans[14].start, 1.1, delta=0.1)
        self.assertEqual((round(plans[20].start, 1), plans[20].joins), (3.1, ()))

    def test_every_length_is_exact_and_every_join_is_inside(self) -> None:
        for seconds, ending in itertools.product((3, 7.77, 29.97, 61), (False, True)):
            with self.subTest(seconds=seconds, ending=ending):
                sound, plan = fit(self.song, seconds, ending)
                self.assertEqual(sound.shape, (round(seconds * SR), 2))
                self.assertTrue(all(0 < join.at < seconds for join in plan.joins))
                self.assertAlmostEqual(
                    plan.end - plan.start + plan.times * (plan.leave - plan.enter), seconds, delta=0.04
                )
                self.assertLessEqual(np.abs(sound).max(), np.abs(self.song).max() * 1.1)


@unittest.skipUnless(HAS_SOUND, "numpy and scipy are not installed")
class OtherSoundTests(unittest.TestCase):
    def test_sound_without_a_beat_gets_a_longer_crossfade(self) -> None:
        sound, plan = fit(pad(20), 45, ending=False)
        self.assertFalse(plan.steady)
        self.assertGreater(plan.crossfade, 10 * CROSSFADE_S)
        self.assertLessEqual(plan.crossfade, SOFT_CROSSFADE_S)
        self.assertEqual(len(sound), 45 * SR)
        loudness = [float(np.sqrt(np.square(part).mean())) for part in np.split(sound, 90)]
        joins = [loudness[round(join.at * 2) + step] for join in plan.joins for step in (-3, -2, -1, 0)]
        self.assertGreater(min(joins), min(loudness[2:-2]) * 0.9)

    def test_crossfade_of_the_same_wave_keeps_its_level(self) -> None:
        time = np.arange(8 * SR) / SR
        tone = 0.5 * np.sin(2 * np.pi * 220 * time)
        sound, plan = fit(np.stack([tone, tone], axis=1), 20, ending=False)
        self.assertGreater(plan.times, 0)
        levels = [float(np.sqrt(np.square(part).mean())) for part in np.split(sound, 400)]
        for level in levels:
            self.assertAlmostEqual(level, 0.5 / np.sqrt(2), delta=0.01)

    def test_sound_that_cannot_be_fitted_is_refused(self) -> None:
        for sound, problem in (
            (np.zeros((5 * SR, 2)), "it is silent"),
            (np.ones((SR // 2, 2)), "only 0.50 s of sound, and fit needs at least 5 s"),
        ):
            with self.subTest(problem), self.assertRaisesRegex(ValueError, problem):
                fit(sound, 10, ending=False)

    def test_joins_are_equally_far_apart(self) -> None:
        joins = Plan(1, 20, leave=16, enter=8, times=3).joins
        self.assertEqual([join.at for join in joins], [15, 23, 31])
        self.assertEqual({(join.leave, join.enter) for join in joins}, {(16, 8)})
        self.assertEqual(Plan(0, 9, leave=8, enter=6, times=2, steady=False).crossfade, 1)


if __name__ == "__main__":
    unittest.main()
