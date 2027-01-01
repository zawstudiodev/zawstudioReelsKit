import unittest
import unittest.mock as mock
from itertools import pairwise
from pathlib import Path

from reelskit.film.clips import _at_speed, chains, clip_notes, invented_frames
from reelskit.film.scene import Clip
from reelskit.film.spec import FilmSpec
from reelskit.film.speed import speed_of
from test_film_clips import part, source


class SpeedCurveTest(unittest.TestCase):
    def test_ramp_has_no_jump_and_inverts_itself(self) -> None:
        curve = speed_of([[0, 1], [1.2, 4], [2.0, 0.5]])
        pieces = curve.pieces(3)
        for before, after in pairwise(pieces):
            self.assertAlmostEqual(before.last, after.first)
            self.assertAlmostEqual(before.start + before.span, after.start)
        for second in (0.3, 1.2, 1.7, 2.0, 2.9):
            self.assertAlmostEqual(curve.output(curve.source(second), 3), second)
        self.assertAlmostEqual(curve.source(1.2), 3.0)

    def test_constant_speed(self) -> None:
        self.assertEqual(speed_of(2).source(3), 6)
        self.assertEqual(speed_of(2).output(6, 3), 3)
        self.assertTrue(speed_of(1).is_normal)

    def test_wrong_values_are_refused(self) -> None:
        for value in (0, 100, True, "fast", [], [[1, 1], [1, 2]], [[-1, 1]], [[0]]):
            with self.subTest(value=value), self.assertRaises(ValueError):
                Clip("a.mp4", speed=value)


class SpeedFilterTest(unittest.TestCase):
    def test_normal_speed_keeps_the_usual_filters(self) -> None:
        self.assertEqual(chains([part()], 0, (1080, 1920), 30), chains([part(speed=1.0)], 0, (1080, 1920), 30))

    def test_frames_are_only_invented_when_the_video_has_too_few(self) -> None:
        self.assertIsNone(invented_frames(speed_of(0.5), 60, 30))
        self.assertEqual(invented_frames(speed_of(0.25), 60, 30), 120)
        self.assertIsNone(invented_frames(speed_of(2), 30, 30))
        graph = chains([part(video=source(rate=30.0, file=Path("a.mp4")), speed=0.5)], 0, (1080, 1920), 30)[0]
        self.assertIn("minterpolate=fps=60.0000", graph)

    def test_the_warning_names_the_lowest_speed_without_invented_frames(self) -> None:
        spec = FilmSpec.from_dict(
            {
                "duration_s": 2,
                "fps": 30,
                "size": [1080, 1920],
                "background": "#000000",
                "font": __file__,
                "scenes": [{"start": 0, "end": 2, "clip": {"file": Path(__file__).name, "speed": [[0, 1], [1, 0.25]]}}],
            }
        )
        self.enterContext(mock.patch("reelskit.film.clips._missing_programs", return_value=[]))
        with mock.patch("reelskit.film.clips.read_source", return_value=source(rate=60.0)):
            [note] = clip_notes(spec, Path(__file__).parent)
        self.assertIn("has 60 fps, so slow motion invents frames. Without them the lowest speed is 0.5", note)

    def test_sound_keeps_its_pitch_and_is_silent_in_a_ramp(self) -> None:
        self.assertIn("atempo=2", _at_speed(speed_of(2), 2))
        filters = _at_speed(speed_of([[1, 1], [2, 2]]), 3)
        self.assertIn("concat=n=3", filters)
        self.assertEqual(filters.count("volume=0"), 1)
        self.assertIn("atempo=2", filters)


if __name__ == "__main__":
    unittest.main()
