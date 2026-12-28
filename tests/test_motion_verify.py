import importlib.util
import unittest

from reelskit.motion import verify


class ChosenFramesTest(unittest.TestCase):
    def test_both_sides_of_the_joins_and_the_ends(self) -> None:
        frames = verify.chosen_frames(72)
        self.assertLessEqual({0, 23, 24, 47, 48, 71}, set(frames))

    def test_a_long_film_stays_short_to_check(self) -> None:
        self.assertLessEqual(len(verify.chosen_frames(5400)), 18)


@unittest.skipUnless(importlib.util.find_spec("numpy"), "numpy is needed")
class DiffersTest(unittest.TestCase):
    def test_same_small_and_different(self) -> None:
        import numpy

        picture = numpy.zeros((200, 500, 3), numpy.uint8)
        picture[50:150, 100:200] = 200
        dither, edge, spot, square = picture.copy(), picture.copy(), picture.copy(), picture.copy()
        dither += 3
        edge[49, 100:200] = 120
        spot[0, :5] = 200
        square[10:40, 300:330] = 200
        found = [verify.differs(picture, other) for other in (picture, dither, edge, spot, square)]
        self.assertEqual(found, ["same", "small", "small", "small", "different"])

    def test_a_moved_shape_differs(self) -> None:
        import numpy

        picture = numpy.zeros((200, 500, 3), numpy.uint8)
        picture[50:150, 100:200] = 200
        self.assertEqual(verify.differs(picture, numpy.roll(picture, 4, axis=1)), "different")


if __name__ == "__main__":
    unittest.main()
