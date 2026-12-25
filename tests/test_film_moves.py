import unittest

from reelskit.film.moves import Move, Step, Track, shown_steps, track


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
        self.assertEqual(moving, "(4.000000-2.500000*st(0,clip((t*30-9)/15,0,1))*ld(0)*(3-2*ld(0)))")


class StepTests(unittest.TestCase):
    def test_every_step_moves_to_its_value(self) -> None:
        steps = [Step(10, 10, "b"), Step(30, 1, "c"), Step(40, 10, "d", is_soft=False)]
        moving = track([5, 9, 9, 1], steps)
        self.assertEqual([moving.at(frame) for frame in (10, 15, 20, 35, 45, 50)], [5, 7, 9, 9, 5, 1])
        self.assertEqual(moving.expression("n").count("clip("), 2)

    def test_even_step_has_no_soft_start(self) -> None:
        moving = track([0, 10], [Step(0, 10, None, is_soft=False)])
        self.assertEqual([moving.at(frame) for frame in range(4)], [0, 1, 2, 3])
        self.assertEqual(moving.expression("n"), "(0.000000+10.000000*st(0,clip((n-0)/10,0,1)))")

    def test_only_the_steps_of_the_scene_are_shown(self) -> None:
        steps = [Step(-30, 10, "over"), Step(-10, 10, "just over"), Step(-5, 10, "running"), Step(60, 5, "too late")]
        self.assertEqual(shown_steps("first", steps, 60), ("just over", steps[2:3]))
        self.assertEqual(shown_steps("first", [], 60), ("first", []))
