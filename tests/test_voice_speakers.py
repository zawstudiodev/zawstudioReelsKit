import importlib.util
import logging
import os
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest import mock

from reelskit.sound import voice, voice_chatterbox, voice_kokoro
from reelskit.sound.voice_model import Line
from support import touch

HAS_NUMPY = importlib.util.find_spec("numpy") is not None
HAS_SCIPY = importlib.util.find_spec("scipy") is not None


class KokoroTests(unittest.TestCase):
    """Stands in for kokoro-onnx, which would need its model."""

    def setUp(self) -> None:
        self.kokoro = mock.Mock()
        self.kokoro.create_timed.return_value = (
            [0.0] * 4,
            24000,
            [SimpleNamespace(phoneme=sign, start=index, end=index + 1) for index, sign in enumerate("hai juu")],
        )
        self.kokoro.tokenizer.phonemize.side_effect = lambda word, _: {"Hi,": "hai", "you!": "juu"}[word]
        package = mock.Mock(Kokoro=mock.Mock(return_value=self.kokoro))
        self.enterContext(mock.patch.dict(sys.modules, kokoro_onnx=package))

    def test_line_is_spoken_with_its_voice_and_the_words_get_times(self) -> None:
        speech = voice_kokoro.load(Path("model"))(Line("Hi, you!", "en", "kokoro", "bf_emma", 1.2))
        self.kokoro.create_timed.assert_called_once_with("Hi, you!", voice="bf_emma", speed=1.2, lang="en-gb")
        self.assertEqual((len(speech.samples), speech.rate), (4, 24000))
        words = [(word.text, word.start, word.end) for word in speech.words or ()]
        self.assertEqual(words, [("Hi,", 0, 3), ("you!", 4, 7)])


class Samples:
    """Stands in for a tensor with one channel."""

    def __init__(self, count: int) -> None:
        self.count = count

    def squeeze(self, _: int) -> Samples:
        return self

    def numpy(self) -> range:
        return range(self.count)


class ChatterboxTests(unittest.TestCase):
    """Stands in for torch and chatterbox-tts, which would need several gigabytes."""

    def setUp(self) -> None:
        self.enterContext(mock.patch.dict(os.environ))
        self.addCleanup(logging.getLogger("chatterbox").setLevel, logging.NOTSET)
        self.model = mock.Mock(sr=10)
        self.torch = mock.Mock()
        self.torch.cuda.is_available.return_value = False
        package: Any = ModuleType("chatterbox")
        module: Any = ModuleType("chatterbox.mtl_tts")
        module.ChatterboxMultilingualTTS = self.loader = mock.Mock()
        self.loader.from_local.return_value = self.model
        modules = {"torch": self.torch, "chatterbox": package, "chatterbox.mtl_tts": module}
        self.enterContext(mock.patch.dict(sys.modules, modules))

    def speak(self, samples: int) -> int:
        self.model.generate.return_value = Samples(samples)
        speech = voice_chatterbox.load(Path("model"))(Line("Zażółć", "pl", "chatterbox", "default", seed=7))
        self.assertIsNone(speech.words)
        self.assertEqual(speech.rate, 10)
        return len(speech.samples)

    def test_only_the_text_and_the_language_reach_the_model(self) -> None:
        """A recording, whose voice the package would copy, is never given."""
        self.assertEqual(self.speak(20), 20)
        self.model.generate.assert_called_once_with("Zażółć", language_id="pl")
        self.model.prepare_conditionals.assert_not_called()
        self.torch.manual_seed.assert_called_once_with(7)
        self.loader.from_local.assert_called_once_with(Path("model"), "cpu")

    def test_nothing_is_loaded_from_the_internet(self) -> None:
        self.speak(20)
        self.assertEqual(os.environ["HF_HUB_OFFLINE"], "1")
        with self.assertRaises(ImportError):
            importlib.import_module("spacy_pkuseg")

    def test_speech_that_the_model_cuts_off_is_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, "chatterbox stops after 39 s of speech, divide the text"):
            self.speak(391)


@unittest.skipUnless(HAS_NUMPY, "needs numpy")
class FileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "voice.wav"

    def test_saved_sound_is_read_back(self) -> None:
        voice.save_wav(self.path, [0.0, 0.5, -1.0, 3.0, float("nan")], 24000)
        with wave.open(str(self.path), "rb") as file:
            self.assertEqual((file.getnchannels(), file.getsampwidth(), file.getframerate()), (1, 2, 24000))
        samples, rate = voice.read_wav(self.path)
        self.assertEqual(rate, 24000)
        for sample, expected in zip(samples.tolist(), (0, 0.5, -1, 1, 0), strict=True):
            self.assertAlmostEqual(sample, expected, places=4)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_file_of_another_kind_is_refused(self) -> None:
        with wave.open(str(self.path), "wb") as file:
            file.setparams((2, 2, 24000, 0, "NONE", ""))
        with self.assertRaisesRegex(ValueError, "is not a mono file with 16 bits"):
            voice.read_wav(self.path)
        touch(self.path, b"no sound")
        with self.assertRaises((wave.Error, EOFError)):
            voice.read_wav(self.path)

    @unittest.skipUnless(HAS_SCIPY, "needs scipy")
    def test_score_of_an_animated_film_gets_its_own_rate(self) -> None:
        from reelskit.sound.synth import SR

        voice.save_wav(self.path, [0.25] * 24000, 24000)
        samples = voice.for_score(self.path)
        self.assertEqual(len(samples), SR)
        self.assertAlmostEqual(float(samples[SR // 2]), 0.25, places=2)


if __name__ == "__main__":
    unittest.main()
