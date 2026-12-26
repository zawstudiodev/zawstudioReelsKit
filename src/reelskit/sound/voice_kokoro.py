"""Speech with Kokoro through ``kokoro-onnx``, an optional package that runs on the processor of this computer."""

from __future__ import annotations

from pathlib import Path

from reelskit.sound.voice_model import Line, Speaker, Speech
from reelskit.sound.voice_words import Sound, follow, script_words

ACCENTS = {"a": "en-us", "b": "en-gb", "e": "es", "f": "fr-fr", "h": "hi", "i": "it", "p": "pt-br"}


def load(folder: Path) -> Speaker:
    """Return the function that speaks. The first letter of a voice stands for its language and accent."""
    from kokoro_onnx import Kokoro

    kokoro = Kokoro(str(folder / "kokoro-v1.0.onnx"), str(folder / "voices-v1.0.bin"))

    def speak(line: Line) -> Speech:
        accent, words = ACCENTS[line.voice[0]], script_words(line.text)
        samples, rate, timings = kokoro.create_timed(line.text, voice=line.voice, speed=line.speed, lang=accent)
        spelled = [kokoro.tokenizer.phonemize(word, accent) for word in words]
        sounds = [Sound(timing.phoneme, float(timing.start), float(timing.end)) for timing in timings]
        return Speech(samples, int(rate), follow(words, spelled, sounds))

    return speak
