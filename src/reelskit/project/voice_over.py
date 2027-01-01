"""Turns the scene texts of ``data/script.json`` into one WAV file and caption times per scene."""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import NamedTuple

from reelskit.project import assets
from reelskit.project.captions import Caption, Word, save
from reelskit.schema import SpecError, read_object
from reelskit.sound.tts import Speech, Voice, write_wav
from reelskit.sound.words import SpokenWord
from reelskit.standards import VOICE_GAP_S, VOICE_MARGIN_S

FILE_NAME = "script.json"
CAPTIONS_NAME = "voice_captions.json"
FOLDER = "voice"

type Listen = Callable[[Path], list[SpokenWord]]


class Scene(NamedTuple):
    text: str
    start: float
    seconds: float | None


class Result(NamedTuple):
    files: list[Path]
    captions: Path
    starts: list[float]
    notes: list[str]


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if value >= 0 else None


def load(data: Path) -> tuple[str, str | None, list[Scene]]:
    """Return the language, the voice and the scenes. A scene without times takes those of ``film.json``."""
    path = data / FILE_NAME
    script = read_object(path)
    written = script.get("scenes")
    if not isinstance(written, list) or not written:
        raise SpecError([f'{path.name}: "scenes" must be a list with {{"text": ...}} objects'])
    film = data / "film.json"
    timed = read_object(film).get("scenes", []) if film.is_file() else []
    scenes: list[Scene] = []
    problems: list[str] = []
    at = 0.0
    for number, item in enumerate(written, start=1):
        text = item.get("text") if isinstance(item, Mapping) else None
        if not isinstance(text, str) or not text.strip():
            problems.append(f'{path.name}: scene {number} needs a "text"')
            continue
        match = timed[number - 1] if isinstance(timed, list) and len(timed) >= number else {}
        start, end = _number(match.get("start")), _number(match.get("end"))
        seconds = _number(item.get("seconds"))
        if seconds is None and start is not None and end is not None:
            seconds = end - start
        start = at if start is None or "seconds" in item else start
        scenes.append(Scene(" ".join(text.split()), start, seconds))
        at = start + (seconds or 0)
    if problems:
        raise SpecError(problems)
    language = str(script.get("language") or "en-us")
    voice = script.get("voice")
    return language, str(voice) if voice else None, scenes


def sentences(text: str) -> list[str]:
    return [part for part in re.split(r"(?<=[.!?\u2026])\s+", text) if part]


def _plain(word: str) -> str:
    return "".join(filter(str.isalnum, word.casefold()))


def _timed(sentence: str, heard: list[SpokenWord], offset: float) -> tuple[Word, ...] | None:
    """Give the words of the script the times of the heard words, only when all of them match."""
    words = sentence.split()
    spoken = [word for word in heard if _plain(word.text)]
    if [_plain(word) for word in words if _plain(word)] != [_plain(word.text) for word in spoken]:
        return None
    times = iter(spoken)
    return tuple(
        Word(word, round(offset + found.start, 3), round(offset + found.end, 3))
        for word in words
        if _plain(word) and (found := next(times))
    )


def _too_long(number: int, scene: Scene, length: float) -> str | None:
    if scene.seconds is None or length + VOICE_MARGIN_S <= scene.seconds:
        return None
    needed = math.ceil((length + VOICE_MARGIN_S) * 10) / 10
    words = len(scene.text.split())
    cut = max(1, math.ceil(words * (1 - scene.seconds / needed)))
    return (
        f"scene {number}: the voice takes {length:.1f} s and the scene {scene.seconds:g} s; "
        f"cut about {cut} words or make the scene at least {needed:g} s long"
    )


def make(
    project: Path, voice: Voice, scenes: list[Scene], listen: Listen | None = None, replace: bool = False
) -> Result:
    """Write the files, mark them as AI-made in the manifest of their folder and save the captions."""
    data = project / "data"
    folder = data / FOLDER
    files = [folder / f"scene-{number:02}.wav" for number in range(1, len(scenes) + 1)]
    if not replace and (old := [file.name for file in files if file.exists()]):
        raise ValueError(f"{', '.join(old)} exists in {folder}, add --replace to make them again")
    folder.mkdir(parents=True, exist_ok=True)
    captions: list[Caption] = []
    notes: list[str] = []
    for number, (scene, file) in enumerate(zip(scenes, files, strict=True), start=1):
        samples: list[float] = []
        rate, offset = 0, 0.0
        for index, sentence in enumerate(sentences(scene.text)):
            speech = voice.say(sentence)
            rate = speech.rate
            if index:
                samples += [0.0] * round(VOICE_GAP_S * rate)
            offset = len(samples) / rate
            samples += speech.samples
            start, end = round(scene.start + offset, 3), round(scene.start + len(samples) / rate, 3)
            words: tuple[Word, ...] | None = None
            if listen:
                write_wav(file, speech)
                words = _timed(sentence, listen(file), scene.start + offset)
                if words is None:
                    notes.append(f"scene {number}: the model heard other words, so a sentence has no word times")
            captions.append(Caption(start, end, sentence, words or ()))
        write_wav(file, Speech(samples, rate))
        if found := _too_long(number, scene, len(samples) / rate):
            notes.append(found)
    mark(folder, files, voice.model)
    path = data / CAPTIONS_NAME
    save(path, captions)
    return Result(files, path, [scene.start for scene in scenes], notes)


def mark(folder: Path, files: list[Path], model: str) -> None:
    """Note in the manifest of the folder that a speech model made these files."""
    if (folder / assets.MANIFEST_NAME).is_file():
        names = {file.name for file in files}
        assets.save_manifest(folder, [item for item in assets.load_manifest(folder) if item.path not in names])
    assets.note_files(folder, "music", files)
    values = {"origin": "ai-generated", "tool": "reels voice", "model": model}
    for record in assets.load_manifest(folder):
        if record.path in {file.name for file in files}:
            assets.note_origin(folder, record.id, values)


def forget(folder: Path, prefix: str, keep: set[str]) -> None:
    """Delete the files of the voice-over whose names start with ``prefix`` and that no longer belong to the film."""
    if not (folder / assets.MANIFEST_NAME).is_file():
        return
    records = assets.load_manifest(folder)
    stale = {
        item.path
        for item in records
        if item.extra.get("tool") == "reels voice" and item.path.startswith(prefix) and item.path not in keep
    }
    for name in stale:
        (folder / name).unlink(missing_ok=True)
    if stale:
        assets.save_manifest(folder, [item for item in records if item.path not in stale])
