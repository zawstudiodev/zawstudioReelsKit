"""Local speech models that read a text aloud. Nothing here uses the network or copies the voice of a person."""

from __future__ import annotations

import importlib
import sys
import wave
from array import array
from collections.abc import Sequence
from pathlib import Path
from typing import NamedTuple, Protocol

KOKORO_FILES = ("kokoro-v1.0.onnx", "voices-v1.0.bin")


class Speech(NamedTuple):
    samples: Sequence[float]
    rate: int


class Voice(Protocol):
    model: str

    def say(self, text: str) -> Speech:
        """Speak the text."""


class Kokoro:
    """Preset voices of Kokoro through ``kokoro-onnx``. Its model has no Polish."""

    model = "Kokoro 1.0"
    languages = ("en-us", "en-gb", "es", "fr-fr", "hi", "it", "ja", "pt-br", "zh")
    voice = "af_heart"

    def __init__(self, folder: Path, language: str, voice: str | None = None) -> None:
        if language not in self.languages:
            raise ValueError(f"Kokoro cannot read '{language}', it reads {', '.join(self.languages)}")
        missing = [name for name in KOKORO_FILES if not (folder / name).is_file()]
        if missing:
            raise FileNotFoundError(
                f"missing {', '.join(missing)} in {folder}: download the files of the kokoro-onnx releases yourself"
            )
        if sys.version_info >= (3, 15):
            raise RuntimeError("kokoro-onnx does not support this Python, use 3.13 or 3.14")
        try:
            module = importlib.import_module("kokoro_onnx")
        except ImportError:
            raise RuntimeError('missing packages: kokoro-onnx. Run: pip install "reelskit[voice]"') from None
        self._engine = module.Kokoro(*(str(folder / name) for name in KOKORO_FILES))
        self._language, self._voice = language, voice or self.voice

    def say(self, text: str) -> Speech:
        samples, rate = self._engine.create(text, voice=self._voice, lang=self._language)
        return Speech(samples.tolist(), int(rate))


PROVIDERS = {"kokoro": Kokoro}


def write_wav(path: Path, speech: Speech) -> None:
    pcm = array("h", (round(max(-1.0, min(1.0, sample)) * 32767) for sample in speech.samples))
    if sys.byteorder == "big":
        pcm.byteswap()
    with wave.open(str(path), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(speech.rate)
        file.writeframes(pcm.tobytes())
