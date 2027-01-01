"""Sounds of a film that captions can describe, for viewers who cannot hear them."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from reelskit.film.spec import VOICE, FilmSpec
from reelskit.motion.render import read_cues
from reelskit.motion.spec import MotionSpec
from reelskit.sound.cues import Cue
from reelskit.standards import SOUND_REPEAT_S

MUSIC_TEXT = "[music]"
CUE_CALL = re.compile(r"(?<![\w$])(cue\(|countdown\((?:[^()]|\([^()]*\))*?\btick\b)")
COMPOSITION_SOUND = re.compile(
    r"<(?:audio|Audio|Html5Audio)\b|data-has-audio=[\"']true"
    r"|<(?:video|Video|OffthreadVideo|Html5Video)\b(?![^>]*\bmuted\b)"
)
COMPOSITION_FILES = (".html", ".js", ".mjs", ".jsx", ".ts", ".tsx")


@dataclass(frozen=True, slots=True)
class Suggestion:
    at: float
    text: str


def has_sound(spec: MotionSpec | FilmSpec) -> bool:
    """Tell if the files of a film give it a sound. The cues of a film page are known only in a browser."""
    if isinstance(spec, MotionSpec):
        return spec.score is not None
    named = (spec.audio, spec.music, spec.voice, *spec.tracks)
    return any(named) or any(scene.clip is not None and scene.clip.volume > 0 for scene in spec.scenes)


def page_calls_cue(page: Path) -> bool:
    """Tell without a browser if a film page asks for sounds.

    It or a script beside it calls ``cue()``, or ``countdown()`` with a ``tick``.
    """
    if not page.is_file():
        return False
    scripts = [page, *page.parent.rglob("*.js"), *page.parent.rglob("*.mjs")]
    return any(CUE_CALL.search(file.read_text("utf-8", errors="replace")) for file in scripts)


def composition_has_sound(page: Path) -> bool:
    """Tell if a HyperFrames or Remotion composition has an audio element or a video that is not muted."""
    if not page.is_file():
        return False
    for folder, folders, names in page.parent.walk():
        folders[:] = [name for name in folders if name != "node_modules"]
        for file in (folder / name for name in names if name.endswith(COMPOSITION_FILES)):
            if COMPOSITION_SOUND.search(file.read_text("utf-8", errors="replace")):
                return True
    return False


def from_cues(cues: Sequence[Cue]) -> list[Suggestion]:
    """Name each cue once, also when it repeats right away, such as keys that are typed."""
    found: list[Suggestion] = []
    last: dict[str, float] = {}
    for cue in sorted(cues, key=lambda cue: cue.at):
        if cue.at - last.get(cue.sound, -SOUND_REPEAT_S) >= SOUND_REPEAT_S:
            found.append(Suggestion(cue.at, f"[{cue.sound.replace('_', ' ').replace('-', ' ')}]"))
        last[cue.sound] = cue.at
    return found


def suggestions(spec: MotionSpec | FilmSpec, root: Path) -> list[Suggestion]:
    """Return the sounds that the project knows about: music, sound tracks and the cues of the film page."""
    if isinstance(spec, MotionSpec):
        music = [Suggestion(0, MUSIC_TEXT)] if spec.score is not None else []
        return music + from_cues(read_cues(spec, root))
    found = [Suggestion(0, MUSIC_TEXT)] if spec.audio or spec.music else []
    starts = {scene.name: scene.start for scene in spec.scenes if scene.name}
    for track in spec.tracks:
        if track.role != VOICE:
            at = track.at + (starts.get(track.scene, 0) if track.scene else 0)
            name = Path(track.file).stem.replace("_", " ").replace("-", " ")
            found.append(Suggestion(max(0.0, at), MUSIC_TEXT if track.role == "music" else f"[{name}]"))
    return sorted(dict.fromkeys(found), key=lambda item: item.at)
