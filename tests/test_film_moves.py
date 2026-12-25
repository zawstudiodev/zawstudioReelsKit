import unittest

from reelskit.film.moves import Move, Track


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

    def test_ffmpeg_gets_the_time_and_not_the_number_of_the_frame(self) -> None:
        self.assertEqual(Track(4).expression(30), "(4.0000)")
        moving = Track(4, (Move(9, 15, -2.5),)).expression(30)
        self.assertEqual(moving, "(4.0000-2.5000*st(0,clip((t*30-9)/15,0,1))*ld(0)*(3-2*ld(0)))")
