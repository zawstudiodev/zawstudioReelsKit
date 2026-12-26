import math
import re
import unittest
from fractions import Fraction
from itertools import pairwise
from pathlib import Path
from unittest import mock

from reelskit.film.clip_speed import Pace, Ramp, read_pace, read_ramp, sound_graph, speed_steps

RAMP: list[list[float]] = [[0.5, 1], [1, 3], [1.5, 3], [2, 0.5]]
EVERY = ("fps=60",)


def computed(expression: str, second: float) -> float:
    """Work out an expression of ffmpeg: ``st`` saves a number, ``ld`` gives it back and ``T`` is the time."""
    numbers: dict[int, float] = {}

    def st(place: int, value: float) -> bool:
        numbers[place] = value
        return True

    steps = re.sub(r"if\(gte\(T,([\d.]+)\),", r"(T<\1 or ", expression).replace(";", " and ")
    eval(steps, {"st": st, "ld": numbers.get, "sqrt": math.sqrt, "T": second})
    return numbers[1]


def pace(speed: object, rate: float, fps: int = 30, length: float = 3) -> Pace:
    return Pace(read_ramp(speed), Fraction(rate), fps, length)


class ReadTests(unittest.TestCase):
    def test_one_number_is_the_same_as_one_point(self) -> None:
        self.assertEqual(read_ramp(2), read_ramp([[0, 2]]))
        self.assertEqual(read_ramp(2), read_ramp([[0.4, 2], [1, 2]]))
        self.assertEqual([read_ramp(value).is_normal for value in (1, 1.0, [[3, 1]], 2)], [True, True, True, False])

    def test_wrong_values_are_refused(self) -> None:
        form = r"^speed must be a number above 0 or points of \[second, speed\], for example \[\[0, 1\], \[1.2, 4\]\]$"
        for value in (0, -1, True, "2", None, math.inf, math.nan, [], [1, 2], [[0, 1, 2]], [[0, 0]], [["0", 1]]):
            with self.subTest(value=value):
                self.assertRaisesRegex(ValueError, form, read_ramp, value)
        for value in ([[-1, 1]], [[1, 1], [1, 2]], [[2, 1], [1, 2]]):
            with self.subTest(value=value):
                self.assertRaisesRegex(ValueError, "must be 0 or more and grow from point to point", read_ramp, value)


class RampTests(unittest.TestCase):
    ramp: Ramp = read_ramp(RAMP)

    def test_position_is_the_way_that_the_clip_has_played(self) -> None:
        for second, expected in ((0, 0), (0.5, 0.5), (0.75, 0.875), (1, 1.5), (1.5, 3), (2, 3.875), (3, 4.375)):
            with self.subTest(second=second):
                self.assertAlmostEqual(self.ramp.position(second), expected)
                self.assertAlmostEqual(self.ramp.moment(expected), second)

    def test_speed_follows_the_points_without_a_jump(self) -> None:
        step = 0.001
        speeds = [
            (self.ramp.position((n + 1) * step) - self.ramp.position(n * step)) / step for n in range(round(3 / step))
        ]
        for second, speed in RAMP:
            self.assertAlmostEqual(speeds[round(second / step)], speed, delta=0.01)
        steepest = max(abs(after - before) for before, after in pairwise(speeds))
        self.assertLess(steepest, 1.01 * 5 * step)

    def test_time_before_the_clip_keeps_the_first_speed(self) -> None:
        self.assertEqual(read_ramp([[0, 2], [1, 1]]).moment(-1), -0.5)

    def test_expression_of_ffmpeg_gives_the_same_moment(self) -> None:
        for speed in (2, RAMP, [[0, 0.25], [1.2, 4]]):
            ramp = read_ramp(speed)
            for number in range(40):
                with self.subTest(speed=speed, number=number):
                    self.assertAlmostEqual(computed(ramp.expression(), number / 10), ramp.moment(number / 10), places=6)

    def test_lowest_speed_counts_only_what_the_film_shows(self) -> None:
        for length, expected in ((0.2, 1), (1.75, 1), (1.9, 1), (1.96, 0.7), (2, 0.5), (math.inf, 0.5)):
            with self.subTest(length=length):
                self.assertAlmostEqual(self.ramp.lowest(length), expected)
        self.assertAlmostEqual(read_ramp([[0, 1], [2, 0.5]]).lowest(1), 0.75)

    def test_parts_with_one_speed_are_found(self) -> None:
        self.assertEqual(self.ramp.even_parts(1.2), [(0, 0.5, 1), (1, 1.2, 3)])
        self.assertEqual(self.ramp.even_parts(3), [(0, 0.5, 1), (1, 1.5, 3), (2, 3, 0.5)])
        self.assertEqual(read_ramp([[0, 1], [2, 0.5]]).even_parts(1), [])


class PaceTests(unittest.TestCase):
    def test_normal_speed_does_not_read_the_file(self) -> None:
        with mock.patch("reelskit.film.clip_speed.picture_rate", return_value=Fraction(60)) as rate:
            self.assertIsNone(read_pace(read_ramp(1), Path("a.mp4"), 30))
            rate.assert_not_called()
            self.assertEqual(read_pace(read_ramp(0.5), Path("a.mp4"), 30, 2), pace(0.5, 60, length=2))

    def test_pictures_are_missing_only_when_the_file_has_too_few(self) -> None:
        for speed, rate, fps, expected in (
            (0.5, 60, 30, False),
            (0.5, 59.94, 30, False),
            (0.5, 50, 30, True),
            (0.8, 25, 30, True),
            (1.5, 24, 30, False),
            (RAMP, 60, 30, False),
            (RAMP, 60, 60, True),
        ):
            with self.subTest(speed=speed, rate=rate, fps=fps):
                self.assertEqual(pace(speed, rate, fps).lacks_pictures, expected)

    def test_warning_names_the_lowest_speed_that_needs_no_invented_picture(self) -> None:
        for speed, rate, fps, needed, given, lowest in (
            (0.25, 60, 30, "speed 0.25 needs 120", "60", 0.5),
            (0.25, 59.94, 30, "speed 0.25 needs 120", "59.94", 0.5),
            (RAMP, 50, 30, "speed 0.5 needs 60", "50", 0.6),
            (0.3, 30, 30, "speed 0.3 needs 100", "30", 1),
            (0.3, 24, 30, "speed 0.3 needs 100", "24", 1),
            (0.2, 120, 50, "speed 0.2 needs 250", "120", 0.42),
        ):
            with self.subTest(speed=speed, rate=rate):
                message = pace(speed, rate, fps).shortage()
                self.assertTrue(
                    message.startswith(f"{needed} pictures per second, but the clip has {given}. "), message
                )
                self.assertTrue(message.endswith(f"The lowest speed without invented pictures is {lowest}"), message)
                self.assertEqual(pace(lowest, rate, fps).lacks_pictures, rate < fps and lowest < 1)

    def test_pictures_around_a_run_are_read_too(self) -> None:
        slow = pace(0.5, 60)
        self.assertEqual([slow.first_picture(frame) for frame in (0, 2, 60)], [0, 0, 57])
        self.assertEqual(slow.pictures(60), 63)


class StepTests(unittest.TestCase):
    def steps(self, own: Pace | None, first: int = 0, *, is_stabilized: bool = False) -> tuple[str, str]:
        found = speed_steps(own, EVERY, "scale=1080:1920", first, is_stabilized=is_stabilized)
        return ",".join(found[0]), ",".join(found[1])

    def test_normal_speed_adds_no_step(self) -> None:
        self.assertEqual(self.steps(None), ("fps=60", ""))

    def test_fast_clip_is_thinned_out_before_its_colors_are_converted(self) -> None:
        early, late = self.steps(pace(4, 60), 45)
        self.assertEqual(late, "")
        self.assertTrue(early.startswith("fps=60,settb=AVTB,setpts="), early)
        self.assertTrue(early.endswith(",fps=30:round=up:start_time=1.500000"), early)

    def test_stabilizer_sees_every_picture_before_the_choice(self) -> None:
        early, late = self.steps(pace(4, 60), is_stabilized=True)
        self.assertEqual(early, "fps=60")
        self.assertTrue(late.endswith(",fps=30:round=up:start_time=0.000000"), late)

    def test_missing_pictures_are_invented_in_the_final_size(self) -> None:
        early, late = self.steps(pace(0.5, 30), 12)
        self.assertEqual(early, "fps=60")
        self.assertTrue(late.startswith("scale=1080:1920,"), late)
        self.assertTrue(late.endswith(",minterpolate=fps=30,trim=start_pts=12"), late)


class SoundTests(unittest.TestCase):
    def test_each_part_with_one_speed_is_played_at_its_place(self) -> None:
        self.assertEqual(
            sound_graph(read_ramp(RAMP), 3, 48000).split(";"),
            [
                "asplit=3[part0][part1][part2]",
                "[part0]atrim=0.000000:0.500000,asetpts=PTS-STARTPTS,afade=t=out:st=0.480000:d=0.02,"
                "atrim=end=0.500000,adelay=0S:all=1[even0]",
                "[part1]atrim=1.500000:3.000000,asetpts=PTS-STARTPTS,atempo=1.732050808,atempo=1.732050808,"
                "afade=t=in:d=0.02,afade=t=out:st=0.480000:d=0.02,atrim=end=0.500000,adelay=48000S:all=1[even1]",
                "[part2]atrim=3.875000:4.375000,asetpts=PTS-STARTPTS,atempo=0.500000000,adelay=960S:all=1,"
                "afade=t=in:d=0.02,atrim=end=1.000000,adelay=96000S:all=1[even2]",
                "[even0][even1][even2]amix=inputs=3:normalize=0",
            ],
        )

    def test_part_shorter_than_two_fades_gets_shorter_ones(self) -> None:
        graph = sound_graph(read_ramp([[0, 1], [1, 3], [1.01, 3], [2, 1]]), 3, 48000)
        self.assertIn(",afade=t=in:d=0.005,afade=t=out:st=0.005000:d=0.005,atrim=end=0.010000,", graph)


if __name__ == "__main__":
    unittest.main()
