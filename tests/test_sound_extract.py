from __future__ import annotations

import subprocess
import unittest
from pathlib import Path
from unittest import mock

from reelskit.sound import extract
from reelskit.sound.loudness import NoSoundTrackError


class SaveSoundTests(unittest.TestCase):
    def run_save(self, kind: str, codec: str, code: int = 0) -> list[str]:
        probed = subprocess.CompletedProcess([], code, codec, "broken file")
        with (
            mock.patch("reelskit.sound.extract.require_ffmpeg"),
            mock.patch("subprocess.run", return_value=probed),
            mock.patch("reelskit.sound.extract.run_ffmpeg") as ffmpeg,
        ):
            extract.save_sound(Path("film.mp4"), Path("sound"), kind)
        return [str(part) for part in ffmpeg.call_args.args]

    def test_encoder_fits_the_format(self) -> None:
        for kind, codec, expected in (("wav", "aac", "pcm_s16le"), ("m4a", "aac", "copy"), ("m4a", "opus", "aac")):
            with self.subTest(kind=kind, codec=codec):
                arguments = self.run_save(kind, f"{codec}\n")
                self.assertEqual(arguments[arguments.index("-c:a") + 1], expected)
                self.assertIn("-vn", arguments)

    def test_film_without_sound(self) -> None:
        with self.assertRaisesRegex(NoSoundTrackError, "no sound track: film.mp4"):
            self.run_save("wav", "")

    def test_broken_file(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "ffprobe failed: broken file"):
            self.run_save("wav", "", code=1)
