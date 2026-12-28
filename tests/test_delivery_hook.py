import shutil
import tempfile
import unittest
from array import array
from pathlib import Path

from reelskit.delivery import hook
from reelskit.delivery.runner import run_ffmpeg
from reelskit.film.spec import load_spec
from reelskit.project import hook_texts
from reelskit.project.captions import Caption
from support import ROOT

PIXELS = 90 * 160


def frame(level: int, stripe: int = 0) -> bytes:
    return bytes([level]) * (PIXELS - stripe) + bytes([255]) * stripe


class PictureMeasuresTest(unittest.TestCase):
    def test_a_flat_still_start_is_reported(self) -> None:
        changes, share, still, flat = hook.picture_measures([frame(0)] * 12 + [frame(200)] * 18)
        self.assertEqual((changes, still, flat), ((1.2,), True, True))
        self.assertLess(share, 0.1)

    def test_a_change_over_several_frames_counts_once(self) -> None:
        frames = [frame(0, 3000), frame(60, 3000), frame(120, 3000), *[frame(120, 3000)] * 10]
        changes, _, still, flat = hook.picture_measures(frames)
        self.assertEqual((changes, still, flat), ((0.1,), False, False))


class FirstSoundTest(unittest.TestCase):
    def test_time_of_the_first_sound_and_none_for_silence(self) -> None:
        silence = array("h", [0]) * 4000
        tone = array("h", [8000, -8000]) * 400
        self.assertEqual(hook.first_sound((silence + tone).tobytes()), 0.5)
        self.assertIsNone(hook.first_sound(silence.tobytes()))


class FilmTextsTest(unittest.TestCase):
    def test_texts_of_the_first_seconds_count(self) -> None:
        spec = load_spec(ROOT / "examples" / "text-film" / "data" / "film.json")
        texts = hook_texts.from_film(spec, [Caption(2.0, 2.5, "late")])
        assert texts.first_s is not None
        self.assertLess(texts.first_s, 3.0)

    def test_no_text(self) -> None:
        self.assertEqual(hook_texts._texts([(5.0, 40.0)]), hook_texts.Texts(None, None))


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is needed")
class RealFilmTest(unittest.TestCase):
    def test_measures_a_black_silent_film(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            film = Path(folder) / "film.mp4"
            run_ffmpeg("-f", "lavfi", "-i", "color=black:s=108x192:d=2", "-pix_fmt", "yuv420p", film)
            start = hook.measure(film)
        self.assertEqual((start.changes, start.still_start, start.flat_start, start.has_sound), ((), True, True, False))


if __name__ == "__main__":
    unittest.main()
