import contextlib
import shutil
import subprocess
import tempfile
import unittest
import wave
from importlib.util import find_spec
from pathlib import Path

from reelskit.film.spec import Audio
from reelskit.schema import SpecError
from support import film_spec

READY = find_spec("numpy") is not None and shutil.which("ffmpeg") is not None


class SpecTests(unittest.TestCase):
    def test_only_two_values(self) -> None:
        with self.assertRaisesRegex(ValueError, "fit must be loop or ending"):
            Audio("a.wav", fit="stretch")

    def test_voice_cannot_be_fitted(self) -> None:
        with self.assertRaisesRegex(SpecError, "not on voice or tracks"):
            film_spec(voice={"file": "a.wav", "fit": "loop"})


@unittest.skipIf(find_spec("numpy") is None, "numpy is not installed")
class ArrangeTests(unittest.TestCase):
    def test_loop_repeats_whole_bars_until_the_end(self) -> None:
        from reelskit.sound.fit import arrange

        borders = [float(second) for second in range(0, 20, 2)]
        plan = arrange(20, 45, "loop", borders, lambda _, __: 0.0, 20)
        self.assertAlmostEqual(45, sum(end - start for start, end in plan.pieces))
        for _, leaves, enters in plan.joins:
            self.assertEqual((0, 0), (leaves % 2, enters % 2))

    def test_ending_stops_with_the_last_note(self) -> None:
        from reelskit.sound.fit import arrange

        borders = [float(second) for second in range(0, 30, 2)]
        for duration in (12, 45):
            plan = arrange(30, duration, "ending", borders, lambda _, __: 0.0, 29)
            self.assertAlmostEqual(duration, sum(end - start for start, end in plan.pieces))
            self.assertEqual(29, plan.pieces[-1][1])
            self.assertEqual(0, plan.joins[-1][2] % 2)

    def test_no_beat_gets_a_longer_join(self) -> None:
        from reelskit.sound.fit import arrange

        plan = arrange(20, 45, "loop", [], lambda _, __: 0.0, 20)
        self.assertFalse(plan.has_beat)
        self.assertEqual(1.5, plan.join_s)


@unittest.skipUnless(READY, "numpy and ffmpeg are needed")
class FilterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))

    def test_short_track_fills_a_long_film(self) -> None:
        from reelskit.film.soundtrack import chosen_part

        click = "aevalsrc=0.8*sin(2*PI*220*t)*exp(-20*mod(t\\,0.5)):d=20:s=48000"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", click, "track.wav"], check=True)
        for mode in ("loop", "ending"):
            file, filters = chosen_part(Audio("track.wav", fit=mode), Path.cwd(), 45)
            out = f"{mode}.wav"
            command = ["ffmpeg", "-v", "error", "-i", str(file), "-af", ",".join(filters), out]
            subprocess.run(command, check=True)
            with wave.open(out, "rb") as sound:
                self.assertAlmostEqual(45, sound.getnframes() / sound.getframerate(), delta=0.1)
