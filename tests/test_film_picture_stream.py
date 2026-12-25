import unittest

from reelskit.film.picture_stream import opened, png
from support import pictures


class PictureTests(unittest.TestCase):
    def test_pixels_come_back_as_they_were(self) -> None:
        gray, colors = [b"\0\x80", b"\xff\x01"], [b"\xff\0\0\x80" * 3]
        self.assertEqual(pictures(png((2, 2), gray)), [gray])
        self.assertEqual(pictures(png((3, 1), colors, has_colors=True), channels=4), [colors])
        self.assertEqual(pictures(png((2, 2), gray) * 2), [gray, gray])


class TimeTests(unittest.TestCase):
    def test_every_picture_waits_for_its_frame(self) -> None:
        self.assertTrue(opened("a.png", "gray", [0, 1, 2], 60).endswith("settb=1/60,setpts='N'"))
        late = opened("a.png", "rgba", [4, 5, 9], 30)
        self.assertEqual(late, "movie=a.png:f=png_pipe,format=rgba,settb=1/30,setpts='N+4*gte(N,0)+3*gte(N,2)'")
