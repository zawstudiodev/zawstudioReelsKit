"""The spoken script of a film: a sound file for every scene, one file for the whole film and the times of the words.

Only `reels voice` uses the folder, so its manifest never stands between another file and the manifest of that file.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from reelskit.project import spoken_captions
from reelskit.project.assets import AssetRecord, load_manifest, save_manifest, sha256_file
from reelskit.project.captions import Caption
from reelskit.project.script import TRACK_NAME, Script, ScriptScene, Slot
from reelskit.schema import build, read_object
from reelskit.sound import voice
from reelskit.sound.voice_model import MODELS, Line, Speaker
from reelskit.sound.words import TIME_DIGITS, SpokenWord
from reelskit.standards import VOICE_GAP_S

FOLDER = Path("assets") / "voice"
FILE_NAME = "voice.json"
LICENSE = "own work, spoken by an AI voice"

type Listener = Callable[[Path, Line], list[SpokenWord]]


@dataclass(frozen=True, slots=True)
class Take:
    """The spoken words of one scene. ``words`` count from the start of ``file`` and ``start`` from the first frame.

    ``line`` is a checksum of the text and the settings of the voice, so a changed scene is known.
    """

    name: str
    file: str
    line: str
    length: float
    start: float = 0.0
    words: tuple[SpokenWord, ...] = ()

    @property
    def end(self) -> float:
        return round(self.start + self.length, TIME_DIGITS)


@dataclass(frozen=True, slots=True)
class VoiceFile:
    """The content of ``data/voice.json``."""

    track: str
    scenes: tuple[Take, ...]


@dataclass(frozen=True, slots=True)
class Overrun:
    """A voice that is longer than its scene. With ``extra_words`` fewer words or a scene until ``end`` it fits."""

    name: str
    length: float
    room: float
    words: int
    extra_words: int
    end: float


def path_of(project: Path) -> Path:
    return project / "data" / FILE_NAME


def track_of(project: Path) -> Path:
    return project / FOLDER / f"{TRACK_NAME}.wav"


def _file_of(project: Path, name: str) -> Path:
    return project / FOLDER / f"{name}.wav"


def _checksum(line: Line) -> str:
    return hashlib.sha256(json.dumps(asdict(line), sort_keys=True).encode()).hexdigest()


def load(project: Path) -> list[Take]:
    path = path_of(project)
    return list(build(VoiceFile, read_object(path), path.name).scenes) if path.is_file() else []


def require_own_files(project: Path, script: Script) -> None:
    """Refuse to replace a sound that this command did not write, such as an own recording of a scene."""
    known = {record.path: record.sha256 for record in load_manifest(project / FOLDER)}
    for name in (*(scene.name for scene in script.scenes), TRACK_NAME):
        path = _file_of(project, name)
        if path.is_file() and known.get(path.name) != sha256_file(path):
            raise FileExistsError(f"{path} is not a file from reels voice, so it stays as it is. Rename or remove it")


class Recorder:
    """Speaks the scenes of a script. A scene that did not change keeps its file, and its model is not even loaded."""

    def __init__(self, project: Path, script: Script) -> None:
        self._project, self._script = project, script
        self._saved = {take.name: take for take in load(project)}
        self._speaker: Speaker | None = None

    def is_saved(self, scene: ScriptScene) -> bool:
        take = self._saved.get(scene.name)
        is_same = take is not None and take.line == _checksum(self._script.line(scene))
        return is_same and _file_of(self._project, scene.name).is_file()

    def take(self, scene: ScriptScene, listen: Listener | None = None) -> Take:
        """Return the sound of a scene. ``listen`` finds the words when the model did not give their times."""
        take = self._saved[scene.name] if self.is_saved(scene) else self._speak(scene)
        if take.words or listen is None:
            return take
        return replace(take, words=tuple(listen(self._project / take.file, self._script.line(scene))))

    def _speak(self, scene: ScriptScene) -> Take:
        """Save the sound with its entries at once, so a run that is stopped goes on with the next scene."""
        self._speaker = self._speaker or voice.speaker(self._script.model)
        line, path = self._script.line(scene), _file_of(self._project, scene.name)
        speech = self._speaker(line)
        voice.save_wav(path, speech.samples, speech.rate)
        length = round(len(speech.samples) / speech.rate, TIME_DIGITS)
        file = path.relative_to(self._project).as_posix()
        self._saved[scene.name] = Take(scene.name, file, _checksum(line), length, words=tuple(speech.words or ()))
        _write_manifest(self._project, self._script, [path])
        _write_times(self._project, list(self._saved.values()))
        return self._saved[scene.name]


def placed(takes: Sequence[Take], slots: Sequence[Slot]) -> list[Take]:
    """Start every voice with its scene, or a short pause after the one before it when the script leaves it open.

    Two voices never speak at once: the later one waits.
    """
    result: list[Take] = []
    for take, slot in zip(takes, slots, strict=True):
        free = result[-1].end if result else 0.0
        follows = free + VOICE_GAP_S if result else 0.0
        start = follows if slot.start is None else max(slot.start, free)
        result.append(replace(take, start=round(start, TIME_DIGITS)))
    return result


def _ends(slots: Sequence[Slot], film_s: float | None) -> list[float | None]:
    """Return where every scene ends. Without an end of its own it lasts until the next one or the end of the film."""
    ends: list[float | None] = []
    following = film_s
    for slot in reversed(slots):
        ends.append(slot.end if slot.end is not None else following)
        following = slot.start
    return ends[::-1]


def rooms(takes: Sequence[Take], slots: Sequence[Slot], film_s: float | None) -> list[float | None]:
    """Return the length of every scene, or None when nothing in the project limits it."""
    starts = [take.start if slot.start is None else slot.start for take, slot in zip(takes, slots, strict=True)]
    pairs = zip(starts, _ends(slots, film_s), strict=True)
    return [None if end is None else max(round(end - start, TIME_DIGITS), 0.0) for start, end in pairs]


def overruns(takes: Sequence[Take], slots: Sequence[Slot], script: Script, film_s: float | None) -> list[Overrun]:
    found = []
    for take, slot, room, scene in zip(takes, slots, rooms(takes, slots, film_s), script.scenes, strict=True):
        if room is None or take.length <= room:
            continue
        start, words = take.start if slot.start is None else slot.start, len(scene.text.split())
        extra = math.ceil(words * (1 - room / take.length))
        end = math.ceil(round((start + take.length) * 10, TIME_DIGITS)) / 10
        found.append(Overrun(take.name, take.length, room, words, extra, end))
    return found


def late(takes: Sequence[Take], slots: Sequence[Slot]) -> list[tuple[str, float]]:
    """Return the voices that had to wait for the one before them, with the seconds."""
    pairs = zip(takes, slots, strict=True)
    waits = [(take.name, round(take.start - slot.start, TIME_DIGITS)) for take, slot in pairs if slot.start is not None]
    return [(name, wait) for name, wait in waits if wait > 0]


def captions(takes: Sequence[Take], film_s: float | None) -> list[Caption]:
    """Return captions with the words of the script. Every scene begins a new one."""
    found: list[Caption] = []
    limits = [*(take.start for take in takes[1:]), film_s]
    for take, limit in zip(takes, limits, strict=True):
        words = [SpokenWord(word.text, take.start + word.start, take.start + word.end) for word in take.words]
        found += spoken_captions.from_words(words, 0.0, limit)
    return found


def _entry(file: Path, script: Script) -> AssetRecord:
    model, scene = MODELS[script.model], () if file.stem == TRACK_NAME else (file.stem,)
    spoken_by = script.voice or model.voices[script.language][0]
    origin = {"origin": "ai-generated", "tool": "reels voice", "model": model.title, "voice": spoken_by}
    return AssetRecord(
        id="-".join((TRACK_NAME, *scene)),
        kind="music",
        path=file.name,
        sha256=sha256_file(file),
        license=LICENSE,
        source="data/script.json",
        tags=("voice", *scene),
        extra=origin,
    )


def _write_manifest(project: Path, script: Script, files: Sequence[Path]) -> None:
    """Mark the files as made by AI. An entry that is already there keeps what a person added to it."""
    folder = project / FOLDER
    old = {record.path: record for record in load_manifest(folder)}
    for file in files:
        entry = _entry(file, script)
        known = old.get(file.name, entry)
        old[file.name] = replace(known, sha256=entry.sha256, extra=known.extra | entry.extra)
    save_manifest(folder, list(old.values()))


def _write_track(project: Path, takes: Sequence[Take]) -> Path:
    import numpy as np

    sounds = [voice.read_wav(project / take.file) for take in takes]
    rate = sounds[0][1]
    whole = np.zeros(max(round(take.start * rate) + len(sound) for take, (sound, _) in zip(takes, sounds, strict=True)))
    for take, (sound, _) in zip(takes, sounds, strict=True):
        start = round(take.start * rate)
        whole[start : start + len(sound)] += sound
    voice.save_wav(track_of(project), whole, rate)
    return track_of(project)


def _write_times(project: Path, takes: Sequence[Take]) -> None:
    content = {"track": track_of(project).relative_to(project).as_posix(), "scenes": list(map(asdict, takes))}
    path_of(project).write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def save(project: Path, script: Script, takes: Sequence[Take]) -> Path:
    """Write the voice of the whole film, the times and the manifest, and return the file with the voice."""
    track = _write_track(project, takes)
    _write_manifest(project, script, [track])
    _write_times(project, takes)
    return track
