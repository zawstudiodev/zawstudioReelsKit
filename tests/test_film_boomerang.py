import unittest
from collections.abc import Callable
from pathlib import Path

from reelskit.film.clips import Part, Source, chains
from reelskit.film.scene import Clip
from reelskit.standards import MAX_BOOMERANG_S

SIZE = (1080, 1920)


def chain(clip: Clip) -> str:
    source = Source(Path("a.mp4"), size=SIZE, duration=10, rate=30)
    return chains([Part(clip, source, range(90))], 1, SIZE, 30)[0]


class BoomerangTests(unittest.TestCase):
    def test_part_plays_forward_backward_and_again(self) -> None:
        built = chain(Clip("a.mp4", boomerang=1))
        for expected in (
            "trim=end_frame=30,split[bf0][bb0];",
            "[bb0]trim=start_frame=1:end_frame=29,reverse",
            "concat=n=2:v=1,loop=loop=-1:size=58,settb=1/30,setpts=N",
        ):
            self.assertIn(expected, built)

    def test_usual_clip_stays_as_it_is(self) -> None:
        self.assertNotIn("reverse", chain(Clip("a.mp4")))

    def test_values_that_do_not_work_are_refused(self) -> None:
        wrong: Callable[[], Clip]
        for wrong, message in (
            (lambda: Clip("a.mp4", boomerang=0.1), "seconds"),
            (lambda: Clip("a.mp4", boomerang=MAX_BOOMERANG_S + 1), "seconds"),
            (lambda: Clip("a.mp4", boomerang=1, volume=1), "volume to 0"),
            (lambda: Clip("a.mp4", boomerang=1, speed=[[0, 1], [1, 0.5]]), "speed ramp"),
            (lambda: Clip("a.mp4", boomerang=1, focus=[[0, 5, 5, 2]]), "focus"),
        ):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                wrong()
