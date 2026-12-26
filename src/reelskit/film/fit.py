"""Music of a text film that is repeated or shortened until it lasts as long as the film."""

from __future__ import annotations

import importlib.util
import tempfile
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from reelskit import progress
from reelskit.film.spec import ENDING, Audio, FilmSpec
from reelskit.film.tracks import start_of
from reelskit.motion.render import packages_fix

if TYPE_CHECKING:
    from reelskit.sound.fit import Plan
    from reelskit.sound.synth import Audio as Samples

PACKAGES = ("numpy", "scipy")
MAX_TRACK_S = 600
AFTER_FILM_S = 1.0


@dataclass(frozen=True, slots=True)
class Fitted:
    """Music in a new ``file``. ``name`` is its place in ``film.json``, ``at`` the second of the film it starts at."""

    name: str
    audio: Audio
    at: float
    file: Path
    plan: Plan


def require_packages() -> None:
    """Stop with the command that installs the packages for the analysis of music."""
    if missing := [name for name in PACKAGES if importlib.util.find_spec(name) is None]:
        raise RuntimeError(f"missing packages: {', '.join(missing)}. Run: {packages_fix()}")


def fit_sound(audio: Audio, root: Path, seconds: float) -> tuple[Samples, Plan]:
    """Read the music and make it last ``seconds``. Only an ending needs the track up to its end."""
    require_packages()
    from reelskit.sound.beats import read_samples
    from reelskit.sound.fit import fit
    from reelskit.sound.synth import SR

    ending, name = audio.fit == ENDING, Path(audio.file).name
    longest = MAX_TRACK_S if ending else seconds
    sound = read_samples((root / audio.file).resolve(), audio.start_s, longest + AFTER_FILM_S, SR, 2).reshape(-1, 2)
    if ending and len(sound) > MAX_TRACK_S * SR:
        reason = f"it plays more than {MAX_TRACK_S} s: raise start_s or save a shorter file"
        raise ValueError(f"cannot find the ending of {name}, {reason}")
    try:
        return fit(sound, seconds, ending)
    except ValueError as error:
        raise ValueError(f"cannot make {name} {seconds:g} s long: {error}") from None


def _chosen(spec: FilmSpec) -> dict[str, tuple[Audio, float]]:
    """Return the music to fit under its place in ``film.json``, with its start in the film."""
    tracks = {f"track {number}": (track, start_of(track, spec)) for number, track in enumerate(spec.tracks, start=1)}
    sounds = {name: (sound, 0.0) for name, sound in spec.sounds.items()} | tracks
    return {name: (audio, start) for name, (audio, start) in sounds.items() if audio.fit}


def _fit(name: str, audio: Audio, at: float, spec: FilmSpec, root: Path, folder: Path) -> Fitted:
    """Save the fitted music under its old name, because messages of a render name the file. Its peaks stay whole."""
    sound, plan = fit_sound(audio, root, spec.duration_s - at)
    from reelskit.sound.mix import write_wav

    file = write_wav(folder / name / f"{Path(audio.file).stem}.wav", sound / max(1, abs(sound).max()))
    return Fitted(name, audio, at, file, plan)


def _with_files(spec: FilmSpec, music: Iterable[Fitted]) -> FilmSpec:
    files = {fit.name: str(fit.file) for fit in music}

    def ready[Sound: Audio](name: str, sound: Sound) -> Sound:
        return replace(sound, file=files[name], start_s=0, fit=None) if name in files else sound

    return replace(
        spec,
        audio=spec.audio and ready("audio", spec.audio),
        music=spec.music and ready("music", spec.music),
        tracks=tuple(ready(f"track {number}", track) for number, track in enumerate(spec.tracks, start=1)),
    )


@contextmanager
def fitted(spec: FilmSpec, root: Path) -> Iterator[tuple[FilmSpec, tuple[Fitted, ...]]]:
    """Yield the film with music files that are as long as the film, and what was done to them."""
    chosen = _chosen(spec)
    if not chosen:
        yield spec, ()
        return
    progress.start("sound")
    with tempfile.TemporaryDirectory(prefix="reels-fit-") as temporary:
        folder = Path(temporary)
        music = tuple(_fit(name, audio, at, spec, root, folder) for name, (audio, at) in chosen.items())
        yield _with_files(spec, music), music
