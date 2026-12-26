import unittest
from itertools import pairwise

from reelskit.film.moves import Ease, Move, Step, Track, shown_steps, track


class TrackTests(unittest.TestCase):
    def test_move_starts_and_ends_softly(self) -> None:
        track = Track(100, (Move(10, 20, 80),))
        self.assertEqual([track.at(frame) for frame in (0, 10, 20, 30, 40)], [100, 100, 140, 180, 180])
        steps = [track.at(frame + 1) - track.at(frame) for frame in range(10, 30)]
        self.assertLess(max(steps[0], steps[-1]), 1)
        self.assertEqual(max(steps), max(steps[9:11]))

    def test_moves_add_up(self) -> None:
        track = Track(0, (Move(0, 10, 50), Move(10, 10, -80)))
        self.assertEqual([track.at(frame) for frame in (10, 20)], [50, -30])

    def test_ffmpeg_gets_the_same_formula(self) -> None:
        self.assertEqual(Track(4).expression("n"), "(4.000000)")
        moving = Track(4, (Move(9, 15, -2.5),)).expression("t*30")
        self.assertEqual(moving, "(4.000000+st(0,clip((t*30-9)/15,0,1))*(0.000000+ld(0)*(-7.500000+ld(0)*5.000000)))")


class StepTests(unittest.TestCase):
    def test_every_step_moves_to_its_value(self) -> None:
        steps = [Step(10, 10, "b"), Step(30, 1, "c"), Step(40, 10, "d", Ease.EVEN)]
        moving = track([5, 9, 9, 1], steps)
        self.assertEqual([moving.at(frame) for frame in (10, 15, 20, 35, 45, 50)], [5, 7, 9, 9, 5, 1])
        self.assertEqual(moving.expression("n").count("clip("), 2)

    def test_even_step_has_no_soft_start(self) -> None:
        moving = track([0, 10], [Step(0, 10, None, Ease.EVEN)])
        self.assertEqual([moving.at(frame) for frame in range(4)], [0, 1, 2, 3])
        self.assertEqual(moving.expression("n"), "(0.000000+10.000000*st(0,clip((n-0)/10,0,1)))")

    def test_flowing_steps_pass_on_their_speed(self) -> None:
        way = [(0, 100), (10, 140), (30, 200), (50, 200), (60, 150), (65, 170)]
        steps = [Step(start, end - start, None, Ease.FLOWING) for (start, _), (end, _) in pairwise(way)]
        moving = track([value for _, value in way], steps)
        speeds = [(moving.at(frame) - moving.at(frame - 0.01)) * 100 for frame in range(66)]
        for frame, value in way:
            self.assertAlmostEqual(moving.at(frame), value)
        self.assertAlmostEqual(speeds[10], 3.484, places=1)
        self.assertLess(max(abs(new - old) for old, new in pairwise(speeds)), 4)
        for frame in (0, 30, 50, 60, 65):
            self.assertAlmostEqual(speeds[frame], 0, places=1)
        self.assertTrue(all(moving.at(frame + 1) >= moving.at(frame) for frame in range(50)))
        self.assertEqual({moving.at(frame) for frame in range(30, 51)}, {200})

    def test_flowing_step_that_waits_starts_softly(self) -> None:
        steps = [Step(0, 10, None, Ease.FLOWING), Step(5, 9, None), Step(20, 10, None, Ease.FLOWING)]
        moving = track([0, 10, 10, 20], steps)
        self.assertEqual([move.enter + move.leave for move in moving.moves], [0, 0])

    def test_only_the_steps_of_the_scene_are_shown(self) -> None:
        steps = [Step(-30, 10, "over"), Step(-10, 10, "just over"), Step(-5, 10, "running"), Step(60, 5, "too late")]
        self.assertEqual(shown_steps("first", steps, 60), ("just over", steps[2:3]))
        self.assertEqual(shown_steps("first", [], 60), ("first", []))
