import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelskit.motion.audio_data import page_script, uses_sound
from reelskit.motion.spec import MotionSpec
from support import touch

HAS_NUMPY = importlib.util.find_spec("numpy") is not None
PROJECT = "work/projects/demo"
SPEC = MotionSpec(f"{PROJECT}/film/index.html", 3)
CURVES = {name: [0.0, 1.0] for name in ("level", "bass", "middle", "high", "hit")}


class PageSoundTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.saved = self.root / PROJECT / "out/audio-data.json"
        touch(self.root / PROJECT / "data/motion.json", b"{}")
        self.film(b"film.audio(t).bass")

    def film(self, scene: bytes) -> None:
        touch(self.root / SPEC.page, b'<script type="module" src="film.js"></script>')
        touch(self.root / PROJECT / "film/film.js", b"import { bar } from './scenes/bar.js';")
        touch(self.root / PROJECT / "film/scenes/bar.js", scene)

    def test_use_is_found_in_every_file_of_the_page(self) -> None:
        for code, used in (
            (b"film.audio(t).bass", True),
            (b"import { audio } from '/@reelskit/motion.js';", True),
            (b"const { audio: sound } = film;", True),
            (b"const audiobook = 1;", False),
            (b"tween(t, 0, 1)", False),
        ):
            with self.subTest(code):
                self.film(code)
                self.assertEqual(uses_sound(SPEC.page, self.root), used)

    def test_page_that_never_asks_for_the_sound_does_not_wait_for_it(self) -> None:
        self.film(b"tween(t, 0, 1)")
        compose = mock.Mock()
        self.assertEqual(page_script(SPEC, self.root, compose), "")
        compose.assert_not_called()
        self.assertFalse(self.saved.exists())

    @unittest.skipUnless(HAS_NUMPY, "numpy is not installed")
    def test_page_gets_the_values_that_are_saved(self) -> None:
        with mock.patch("reelskit.sound.envelopes.measure", return_value=CURVES) as measure:
            script = page_script(SPEC, self.root, lambda target: target)
        self.assertEqual((measure.call_args.args[0].name, measure.call_args.args[1]), ("score.wav", 3))
        self.assertEqual(json.loads(self.saved.read_text(encoding="utf-8")), {"rate": 100, **CURVES})
        self.assertEqual(script, f"window.filmAudio = {self.saved.read_text(encoding='utf-8').strip()};")

    @unittest.skipUnless(HAS_NUMPY, "numpy is not installed")
    def test_film_without_sound_gets_zeros(self) -> None:
        script = page_script(SPEC, self.root, lambda _: None)
        values = json.loads(script.removeprefix("window.filmAudio = ").removesuffix(";"))
        self.assertEqual(values, {"rate": 100, **{name: [0.0] for name in CURVES}})

    @unittest.skipUnless(HAS_NUMPY, "numpy is not installed")
    def test_page_outside_a_project_saves_nothing(self) -> None:
        (self.root / PROJECT / "data/motion.json").unlink()
        self.assertIn("filmAudio", page_script(SPEC, self.root, lambda _: None))
        self.assertFalse(self.saved.parent.exists())
