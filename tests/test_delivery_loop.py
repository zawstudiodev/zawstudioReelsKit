import itertools
import math
import tempfile
import unittest
from array import array
from collections.abc import Callable
from pathlib import Path
from unittest import mock

from reelskit.delivery.loop import (
    CLEAR_JUMP,
    CLICK,
    LEVEL_JUMP,
    SMALL_JUMP,
    SMOOTH,
    Loop,
    check,
    judge_picture,
    judge_sound,
    save_preview,
)
from support import touch

SIDE = 60


class PictureTests(unittest.TestCase):
    def test_limits_match_measured_films(self) -> None:
        for name, usual, join, expected in (
            ("template film that loops", 0.976, 1.014, SMOOTH),
            ("fast disc", 1.0, 1.0, SMOOTH),
            ("fast disc without its last frame", 1.0, 1.9, SMOOTH),
            ("fast disc without its last 2 frames", 1.0, 2.8, SMALL_JUMP),
            ("fast disc without its last 3 frames", 1.0, 3.6, SMALL_JUMP),
            ("fast disc without its last 5 frames", 1.0, 5.2, CLEAR_JUMP),
            ("animated film with an ending", 1.17, 18.65, CLEAR_JUMP),
            ("text film with an ending", 0.004, 2.845, CLEAR_JUMP),
        ):
            with self.subTest(name):
                self.assertEqual(judge_picture([usual] * 89 + [join], SIDE), expected)

    def test_tiny_change_in_a_still_film_is_smooth(self) -> None:
        self.assertEqual(judge_picture([0.0] * 59 + [0.09], SIDE), SMOOTH)
        self.assertEqual(judge_picture([0.0] * 59 + [0.3], SIDE), CLEAR_JUMP)

    def test_cut_near_the_join_does_not_hide_a_jump(self) -> None:
        self.assertEqual(judge_picture([1.0] * 80 + [20.0] + [1.0] * 8 + [10.0], SIDE), CLEAR_JUMP)

    def test_only_movement_near_the_join_counts(self) -> None:
        slow, fast = [0.5] * SIDE, [10.0] * SIDE
        self.assertEqual(judge_picture([*slow, *fast, *slow, 9.0], SIDE), CLEAR_JUMP)
        self.assertEqual(judge_picture([*fast, *slow, *fast, 9.0], SIDE), SMOOTH)

    def test_film_with_one_frame_is_smooth(self) -> None:
        self.assertEqual(judge_picture([0.0], 1), SMOOTH)


Wave = Callable[[float], float]


def tone(hertz: float, volume: float = 0.5) -> Wave:
    return lambda moment: volume * math.sin(2 * math.pi * hertz * moment)


def film_sound(left: Wave, right: Wave | None = None, seconds: float = 2) -> array[int]:
    moments = (index / 48000 for index in range(round(seconds * 48000)))
    pairs = ((left(moment), (right or left)(moment)) for moment in moments)
    return array("h", (round(value * 32767) for value in itertools.chain.from_iterable(pairs)))


class SoundTests(unittest.TestCase):
    def test_whole_periods_are_smooth(self) -> None:
        self.assertEqual(judge_sound(film_sound(tone(220))), SMOOTH)

    def test_wave_cut_at_its_top_clicks(self) -> None:
        self.assertEqual(judge_sound(film_sound(tone(220.125))), CLICK)

    def test_step_is_a_click_above_five_times_the_steps_of_the_wave(self) -> None:
        largest_step = math.tau * 1000 / 48000
        for ratio, expected in ((4.7, SMOOTH), (5.3, CLICK)):
            with self.subTest(ratio=ratio):
                periods = 2000 + math.asin(ratio * largest_step) / math.tau
                self.assertEqual(judge_sound(film_sound(tone(periods / (2 - 1 / 48000)))), expected)

    def test_step_that_is_too_quiet_to_matter_is_smooth(self) -> None:
        for volume, expected in ((0.02, SMOOTH), (0.03, CLICK)):
            with self.subTest(volume=volume):
                self.assertEqual(judge_sound(film_sound(tone(220.125, volume))), expected)

    def test_click_in_one_channel_is_heard(self) -> None:
        for channels in ((tone(220), tone(220.125)), (tone(220.125), tone(220))):
            self.assertEqual(judge_sound(film_sound(*channels)), CLICK)

    def test_sharp_edges_of_a_wave_are_not_a_click(self) -> None:
        def saw(moment: float) -> float:
            return 0.6 * (moment * 110 % 1) - 0.3

        self.assertEqual(judge_sound(film_sound(saw)), SMOOTH)

    def test_ends_blurred_by_compression_do_not_hide_a_click(self) -> None:
        sound = film_sound(tone(220.125))
        sound[20:22] = array("h", [-20000, -20000])
        self.assertEqual(judge_sound(sound), CLICK)

    def test_silence_at_the_join_is_smooth(self) -> None:
        self.assertEqual(judge_sound(film_sound(lambda moment: 0.0)), SMOOTH)
        self.assertEqual(
            judge_sound(film_sound(lambda moment: tone(220)(moment) * math.sin(math.pi * moment / 2) ** 2)), SMOOTH
        )

    def test_sound_that_fades_out_and_starts_at_full_volume_jumps(self) -> None:
        def fading(moment: float) -> float:
            return tone(220)(moment) * min(1.0, 3 - moment)

        self.assertEqual(judge_sound(film_sound(fading, seconds=3)), LEVEL_JUMP)

    def test_small_change_in_level_is_smooth(self) -> None:
        def falling(decibels: float) -> Wave:
            return lambda moment: tone(220)(moment) * 10 ** (-decibels * moment / 60)

        self.assertEqual(judge_sound(film_sound(falling(5), seconds=3)), SMOOTH)
        self.assertEqual(judge_sound(film_sound(falling(8), seconds=3)), LEVEL_JUMP)

    def test_beat_that_gets_louder_before_every_hit_is_smooth(self) -> None:
        def beat(moment: float) -> float:
            return tone(80)(moment) * math.exp(-8 * (moment % 1))

        self.assertEqual(judge_sound(film_sound(beat, seconds=3)), SMOOTH)

    def test_both_problems_are_named(self) -> None:
        self.assertEqual(
            judge_sound(film_sound(lambda moment: 0.0 if moment < 1 else tone(220.125)(moment))),
            "click at the join and jump in loudness",
        )

    def test_sound_shorter_than_a_measured_window_is_judged(self) -> None:
        self.assertEqual(judge_sound(film_sound(tone(220), seconds=0.05)), SMOOTH)


class FilmTests(unittest.TestCase):
    def setUp(self) -> None:
        self.film = Path(self.enterContext(tempfile.TemporaryDirectory())) / "Zażółć.mp4"

    def test_missing_file_is_named(self) -> None:
        with self.assertRaisesRegex(FileNotFoundError, r"the file does not exist: .*Zażółć\.mp4"):
            check(self.film)

    def test_missing_programs_are_named(self) -> None:
        touch(self.film)
        with (
            mock.patch("shutil.which", return_value=None),
            self.assertRaisesRegex(RuntimeError, "ffmpeg and ffprobe not found in PATH"),
        ):
            check(self.film)

    def test_preview_never_replaces_the_film(self) -> None:
        touch(self.film)
        loop = Loop(self.film, 1080, 1920, 30, 90, SMOOTH, SMOOTH)
        with self.assertRaisesRegex(ValueError, "a preview cannot replace the film"):
            save_preview(loop, self.film.parent / "out" / ".." / self.film.name)
        self.assertEqual(self.film.read_bytes(), b"x")

    def test_only_smooth_and_missing_sound_make_a_smooth_loop(self) -> None:
        for picture, sound, smooth in (
            (SMOOTH, SMOOTH, True),
            (SMOOTH, "none", True),
            (SMALL_JUMP, SMOOTH, False),
            (SMOOTH, CLICK, False),
        ):
            loop = Loop(self.film, 1080, 1920, 30, 90, picture, sound)
            self.assertEqual((loop.smooth, str(loop)), (smooth, f"picture: {picture}, sound: {sound}"))


if __name__ == "__main__":
    unittest.main()
