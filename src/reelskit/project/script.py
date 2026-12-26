"""The script of a voice-over ``data/script.json``: what the voice says in each scene of the film."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from reelskit.delivery import settings
from reelskit.film.spec import load_spec
from reelskit.schema import SpecError, build, read_object
from reelskit.sound.voice_model import DEFAULT, MODELS, Line
from reelskit.standards import MAX_VOICE_SPEED, MIN_VOICE_SPEED

FILE_NAME = "script.json"
TRACK_NAME = "voice-over"
EXAMPLE = '{"language": "en", "scenes": [{"name": "hook", "text": "Three mistakes in every reel.", "scene": 1}]}'
_NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


@dataclass(frozen=True, slots=True)
class ScriptScene:
    """The words for one scene. ``scene`` is its number in ``film.json``. Another film gives the seconds itself."""

    name: str
    text: str
    scene: int | None = None
    start: float | None = None
    end: float | None = None
    seed: int = 0

    def __post_init__(self) -> None:
        if not _NAME.fullmatch(self.name) or self.name == TRACK_NAME:
            raise ValueError(
                f"name must have only a-z, 0-9 and single hyphens and not be {TRACK_NAME}, not '{self.name}'"
            )
        if not any(map(str.isalnum, self.text)):
            raise ValueError("text is empty")
        if self.seed < 0:
            raise ValueError(f"seed must be 0 or more, not {self.seed}")
        self._check_time()

    def _check_time(self) -> None:
        if self.scene is not None and (self.start, self.end) != (None, None):
            raise ValueError("scene already gives the time, so leave out start and end")
        if self.end is not None and self.start is None:
            raise ValueError("end works only together with start")
        if self.start is not None and (self.start < 0 or (self.end is not None and self.end <= self.start)):
            raise ValueError("start must be 0 or more and lower than end")


@dataclass(frozen=True, slots=True)
class Script:
    language: str
    scenes: tuple[ScriptScene, ...]
    model: str = DEFAULT
    voice: str = ""
    speed: float = 1.0

    def __post_init__(self) -> None:
        if (model := MODELS.get(self.model)) is None:
            raise ValueError(f"unknown voice model '{self.model}', use one of: {', '.join(MODELS)}")
        if self.language not in model.voices:
            raise ValueError(f"{model.name} does not speak '{self.language}', it knows: {', '.join(model.voices)}")
        if self.voice and self.voice not in model.voices[self.language]:
            choices = ", ".join(model.voices[self.language])
            raise ValueError(f"unknown voice '{self.voice}' for '{self.language}', use one of: {choices}")
        if not MIN_VOICE_SPEED <= self.speed <= MAX_VOICE_SPEED:
            raise ValueError(f"speed must be from {MIN_VOICE_SPEED:g} to {MAX_VOICE_SPEED:g}, not {self.speed:g}")
        if self.speed != 1 and not model.has_speed:
            raise ValueError(f"{model.name} has only its own speed, so leave out speed")
        self._check_scenes()

    def _check_scenes(self) -> None:
        if not self.scenes:
            raise ValueError("scenes is empty, add at least one scene")
        names = [scene.name for scene in self.scenes]
        if twice := next((name for name in names if names.count(name) > 1), None):
            raise ValueError(f"the name {twice} is used twice, every scene needs its own")

    def line(self, scene: ScriptScene) -> Line:
        voice = self.voice or MODELS[self.model].voices[self.language][0]
        return Line(" ".join(scene.text.split()), self.language, self.model, voice, self.speed, scene.seed)


@dataclass(frozen=True, slots=True)
class Slot:
    """The time of a scene in the film. ``start`` is None when the script leaves it open."""

    start: float | None = None
    end: float | None = None


def path_of(project_dir: Path) -> Path:
    return project_dir / "data" / FILE_NAME


def load(project_dir: Path) -> Script:
    path = path_of(project_dir)
    if not path.is_file():
        raise FileNotFoundError(f"no {path}, write there what the voice says, for example {EXAMPLE}")
    return build(Script, read_object(path), path.name)


def _film_slots(project_dir: Path) -> list[Slot]:
    """Return the times of the scenes of a text film. The scenes of other films are only in their page."""
    path = settings.engine_file(project_dir)
    if path is None or path.name != "film.json":
        return []
    return [Slot(scene.start, scene.end) for scene in load_spec(path).scenes]


def _slot(scene: ScriptScene, film: Sequence[Slot]) -> Slot:
    if scene.scene is None:
        return Slot(scene.start, scene.end)
    if not film:
        raise ValueError(f"{scene.name}: scene needs a film.json with scenes, give start and end instead")
    if not 1 <= scene.scene <= len(film):
        raise ValueError(f"{scene.name}: scene must be from 1 to {len(film)}, as in film.json, not {scene.scene}")
    return film[scene.scene - 1]


def slots(project_dir: Path, script: Script) -> list[Slot]:
    """Return the time of every scene of the script. They must be in the order of the film."""
    film = _film_slots(project_dir) if any(scene.scene is not None for scene in script.scenes) else []
    found: list[Slot] = []
    problems: list[str] = []
    latest = 0.0
    for scene in script.scenes:
        try:
            slot = _slot(scene, film)
        except ValueError as error:
            problems.append(f"{FILE_NAME}: {error}")
            continue
        if slot.start is not None and slot.start < latest:
            problems.append(f"{FILE_NAME}: {scene.name}: starts before the scene above it, write them in their order")
        latest = max(latest, slot.start or 0.0)
        found.append(slot)
    if problems:
        raise SpecError(problems)
    return found
