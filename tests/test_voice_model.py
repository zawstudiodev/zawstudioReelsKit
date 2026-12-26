import hashlib
import importlib.util
import os
import sys
import tempfile
import tomllib
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from reelskit.download import DownloadError
from reelskit.sound import voice, voice_model
from reelskit.sound.voice_kokoro import ACCENTS
from reelskit.sound.voice_model import MODELS, ModelFile, VoiceModel
from stand_in_server import stand_in
from support import ROOT, touch


class ModelTests(unittest.TestCase):
    def test_files_of_every_model_never_change(self) -> None:
        for name, model in MODELS.items():
            for file in model.files:
                with self.subTest(name, file=file.name):
                    self.assertRegex(file.address, r"^https://\S+/(download/model-files-v1\.1|resolve/[0-9a-f]{40})/")
                    self.assertRegex(file.sha256, "^[0-9a-f]{64}$")
                    self.assertGreater(file.size, 0)

    def test_every_model_can_be_installed_and_loaded(self) -> None:
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        self.assertIn(voice_model.DEFAULT, MODELS)
        self.assertEqual(MODELS.keys(), voice.LOADERS.keys())
        for name, model in MODELS.items():
            with self.subTest(name):
                self.assertEqual(model.name, name)
                extra = " ".join(project["optional-dependencies"][model.extra])
                for package in model.packages.values():
                    self.assertIn(package, extra)

    def test_voices_of_kokoro_speak_the_language_that_lists_them(self) -> None:
        for language, names in MODELS["kokoro"].voices.items():
            for name in names:
                with self.subTest(name):
                    self.assertEqual(ACCENTS[name[0]].partition("-")[0], language)

    def test_models_wait_in_the_cache_folder_of_the_system(self) -> None:
        home = Path("home")
        for system, variables, expected in (
            ("win32", {"LOCALAPPDATA": "local"}, Path("local")),
            ("win32", {}, home / "AppData/Local"),
            ("darwin", {}, home / "Library/Caches"),
            ("linux", {}, home / ".cache"),
            ("linux", {"XDG_CACHE_HOME": "cache"}, Path("cache")),
        ):
            with (
                self.subTest(system, variables=variables),
                mock.patch.object(sys, "platform", system),
                mock.patch.dict(os.environ, variables, clear=True),
                mock.patch.object(Path, "home", return_value=home),
            ):
                folder = voice_model.folder_of(MODELS["kokoro"])
                self.assertEqual(folder, expected / "zawstudioReelsKit" / "voices" / "kokoro")

    def test_missing_package_comes_with_the_extra(self) -> None:
        with mock.patch.object(importlib.util, "find_spec", return_value=None):
            for name, message in (
                ("kokoro", r"^missing packages: kokoro-onnx\. Run: .*\[voice\]"),
                ("chatterbox", r"^missing packages: chatterbox-tts\. Run: .*\[voice-chatterbox\]"),
            ):
                with self.subTest(name), self.assertRaisesRegex(RuntimeError, message):
                    voice.speaker(name)


class DownloadTests(unittest.TestCase):
    """A server on this computer gives the files, so no test uses the network."""

    def setUp(self) -> None:
        self.cache = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.object(voice_model, "folder_of", return_value=self.cache / "own"))
        self.enterContext(mock.patch.object(voice_model, "missing_packages", return_value=[]))
        self.server = self.enterContext(stand_in())
        self.server.answers["/model/voices.bin"] = b"voices"
        checksum = hashlib.sha256(b"voices").hexdigest()
        self.file = ModelFile(f"{self.server.address}/model/voices.bin", len(b"voices"), checksum)
        self.model: VoiceModel = replace(MODELS["kokoro"], files=(self.file,))

    def test_file_gets_its_place_after_its_checksum_was_compared(self) -> None:
        self.assertEqual(voice_model.missing_files(self.model), [self.file])
        with self.assertRaisesRegex(FileNotFoundError, "kokoro is not on this computer yet, reels voice can download"):
            voice_model.require(self.model)
        voice_model.download(self.model, self.file)
        self.assertEqual([path.name for path in (self.cache / "own").iterdir()], ["voices.bin"])
        self.assertEqual(voice_model.missing_files(self.model), [])
        self.assertEqual(voice_model.require(self.model), self.cache / "own")
        self.assertEqual(self.server.paths, ["/model/voices.bin"])

    def test_other_file_under_the_same_address_is_deleted(self) -> None:
        self.server.answers["/model/voices.bin"] = b"VOICES"
        with self.assertRaisesRegex(RuntimeError, r"voices\.bin is not the published file of the voice model kokoro"):
            voice_model.download(self.model, self.file)
        self.assertEqual(list((self.cache / "own").iterdir()), [])

    def test_failed_download_leaves_nothing(self) -> None:
        self.server.answers.clear()
        with self.assertRaises(DownloadError):
            voice_model.download(self.model, self.file)
        self.assertEqual(list((self.cache / "own").iterdir()), [])

    def test_file_with_another_size_is_loaded_again(self) -> None:
        touch(self.cache / "own" / "voices.bin", b"half")
        self.assertEqual(voice_model.missing_files(self.model), [self.file])


if __name__ == "__main__":
    unittest.main()
