import contextlib
import json
import tempfile
import unittest
import unittest.mock as mock
from pathlib import Path

from reelskit.cli.app import main
from reelskit.film.ffmpeg import build_filter_graph
from reelskit.schema import SpecError
from support import film_spec, quiet, touch


class WaveformTests(unittest.TestCase):
    def test_line_follows_the_voice_from_its_start(self) -> None:
        graph = build_filter_graph(film_spec(voice={"file": "talk.wav", "start_s": 2}, waveform={}))
        self.assertIn("amovie=wave-sound,atrim=start=2,", graph)
        self.assertIn("showwaves=s=864x360", graph)

    def test_it_needs_a_sound(self) -> None:
        with self.assertRaisesRegex(SpecError, "needs the ffmpeg provider and a voice or audio"):
            film_spec(waveform={})

    def test_it_stays_in_the_frame(self) -> None:
        with self.assertRaisesRegex(SpecError, "below the frame"):
            film_spec(voice={"file": "talk.wav"}, waveform={"y": 1800})


class CommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.project = Path("work", "projects", "talk")
        (self.project / "data").mkdir(parents=True)
        touch(Path("talk.wav"))
        touch(Path("talk.srt"), b"1\n00:00:00,000 --> 00:00:02,000\nHello\n")
        touch(Path("font.ttf"))

    def run_command(self, *more: str) -> int:
        with (
            mock.patch("reelskit.cli.audiogram.remaining", return_value=12.01),
            mock.patch("reelskit.cli.audiogram.load_spec"),
            quiet(),
        ):
            return main(["audiogram", "talk.wav", str(self.project), "--font", "font.ttf", *more])

    def test_film_with_waveform_and_captions(self) -> None:
        self.assertEqual(0, self.run_command())
        film = json.loads((self.project / "data" / "film.json").read_text(encoding="utf-8"))
        self.assertEqual(12.033, film["duration_s"])
        self.assertEqual({"file": "talk.wav"}, film["voice"])
        self.assertIn("waveform", film)
        self.assertEqual("work/projects/talk/data/captions.json", film["captions"]["file"])
        self.assertTrue((self.project / "data" / "captions.json").is_file())

    def test_an_old_film_stays_without_replace(self) -> None:
        self.run_command()
        self.assertNotEqual(0, self.run_command())
        self.assertEqual(0, self.run_command("--replace", "--title", "Two"))
