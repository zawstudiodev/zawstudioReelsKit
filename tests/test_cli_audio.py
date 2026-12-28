from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import support
from reelskit.cli.app import main


class AudioCommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.project = Path("demo")
        support.touch(self.project / "data" / "film.json", b"{}")

    def run_audio(self, *options: str) -> tuple[int, str]:
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = main(["audio", str(self.project), *options])
        return code, output.getvalue()

    def save(self, *options: str) -> tuple[Path, str]:
        support.touch(self.project / "out" / "demo.mp4", b"film")
        with patch("reelskit.cli.audio.save_sound", side_effect=lambda _, out, __: out.write_bytes(b"sound")):
            code, output = self.run_audio(*options)
        self.assertEqual(code, 0, output)
        saved = output.strip().rpartition(": ")[2]
        return Path(saved), output

    def test_sound_goes_next_to_the_film(self) -> None:
        for options, name in ((), "demo.wav"), (("--format", "m4a"), "demo.m4a"):
            with self.subTest(name):
                saved, _ = self.save(*options)
                self.assertEqual(saved, self.project / "out" / name)
                self.assertEqual(saved.read_bytes(), b"sound")

    def test_ending_of_out_chooses_the_format(self) -> None:
        saved, _ = self.save("--out", "teaser.M4A")
        self.assertEqual(saved, Path("teaser.M4A"))

    def test_ending_must_fit_the_format(self) -> None:
        support.touch(self.project / "out" / "demo.mp4", b"film")
        code, output = self.run_audio("--format", "wav", "--out", "teaser.m4a")
        self.assertNotEqual(code, 0)
        self.assertIn("--out must end with .wav", output)

    def test_film_must_be_rendered_first(self) -> None:
        code, output = self.run_audio()
        self.assertNotEqual(code, 0)
        self.assertIn("run `reels render", output)
