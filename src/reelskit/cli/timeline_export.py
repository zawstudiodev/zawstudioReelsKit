"""``reels export --timeline otio``: the finished film as scenes, sounds and markers for a video editor."""

from __future__ import annotations

import argparse
import itertools
import shutil
from collections.abc import Sequence
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.checks import require_engine_file
from reelskit.delivery import otio
from reelskit.delivery.footage import probe
from reelskit.delivery.freshness import changed_file, changed_input, inputs
from reelskit.delivery.output import replacing
from reelskit.delivery.runner import require_ffmpeg, run_ffmpeg
from reelskit.delivery.video_input import video_input
from reelskit.film import spec as film_spec
from reelskit.film import stems
from reelskit.film.soundtrack import has_sound
from reelskit.project import captions, mask
from reelskit.project.beats import FILE_NAME as BEATS_FILE
from reelskit.project.results import claim_results, finished_film
from reelskit.project.subtitles import subrip
from reelskit.project.timeline import found_changes, load_beats
from reelskit.shell import quoted

FOLDER = "timeline"
NOT_WITH_TIMELINE = ("platform", "dry_run", "out", "yes", "stems", "cover_at", "keep")
SOUND_TRACKS = {"voice": "Voice", "music": "Music", "effect": "Effects", "clips": "Sound of the clips"}
CAPTIONS_FILE = "captions.srt"


def _require_options(args: argparse.Namespace) -> None:
    given = [f"--{name.replace('_', '-')}" for name in NOT_WITH_TIMELINE if getattr(args, name) not in (None, False)]
    if given:
        raise ValueError(f"--timeline cuts the finished film and renders nothing, remove {', '.join(given)}")


class Folder:
    """The files of one export."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.files: list[str] = []

    def copy(self, source: Path, name: str) -> None:
        with replacing(self.path / name) as unfinished:
            shutil.copyfile(source, unfinished)
        self.files.append(name)

    def write(self, name: str, text: str) -> None:
        with replacing(self.path / name) as unfinished:
            unfinished.write_text(text, encoding="utf-8", newline="\n")
        self.files.append(name)

    def cut(self, name: str, *arguments: str | Path) -> None:
        with replacing(self.path / name) as unfinished:
            run_ffmpeg(*arguments, unfinished.absolute())
        self.files.append(name)


def _boundaries(spec: film_spec.FilmSpec | None, film: Path, fps: float, total: int) -> list[int]:
    """Return the first frame of every scene and the end of the film."""
    if spec is not None and spec.scenes:
        changes = [time for scene in spec.scenes for time in (scene.start, scene.end)]
    else:
        changes = found_changes(film)
    return sorted({0, total, *(frame for time in changes if 0 < (frame := round(time * fps)) < total)})


def _scenes(folder: Folder, film: Path, edges: Sequence[int], fps: float) -> list[otio.Media]:
    scenes = []
    encode = ("-an", "-c:v", "libx264", "-preset", "medium", "-crf", "12", "-pix_fmt", "yuv420p")
    for number, (start, end) in enumerate(itertools.pairwise(edges), 1):
        name = f"scene-{number:02}.mp4"
        seek = ("-ss", f"{max(0, start - 0.25) / fps:.6f}")
        folder.cut(name, *seek, *video_input(film), "-map", "0:v:0", "-frames:v", str(end - start), *encode)
        scenes.append(otio.Media(name, end - start))
    return scenes


def _sounds(folder: Folder, project: Path, film: Path, total: int, fps: float) -> list[tuple[str, otio.Media]]:
    """Take the stems of the render when they are up to date, and else the whole sound of the film."""
    masked = (project / "data" / mask.FILE_NAME).is_file()
    files = {} if masked else stems.stem_files(film)
    found = []
    for role, track in SOUND_TRACKS.items():
        stem = files.get(role)
        if stem is None or not stem.is_file():
            continue
        if changed_file(inputs(project, Path.cwd()), stem):
            console.warning(f"timeline: {stem.name} is older than the project, so it is left out")
            continue
        folder.copy(stem, f"{role}.wav")
        found.append((track, otio.Media(f"{role}.wav", total)))
    if not found and has_sound(film):
        console.warning("timeline: no stems, so the sound is one track. `reels render --stems` saves them")
        sound = ("-map", "0:a:0", "-vn", "-t", f"{total / fps:.6f}", "-ar", "48000", "-c:a", "pcm_s16le")
        folder.cut("sound.wav", *video_input(film), *sound)
        found.append(("Sound", otio.Media("sound.wav", total)))
    return found


def _captions(folder: Folder, spec: film_spec.FilmSpec | None, engine: Path, fps: float) -> list[otio.Note]:
    file = Path(spec.captions.file) if spec and spec.captions else engine.with_name(captions.FILE_NAME)
    if not file.is_file():
        return []
    found = mask.captions_of(file, engine.parent)
    folder.write(CAPTIONS_FILE, subrip(found))
    return [
        otio.Note(caption.text, round(caption.start * fps), max(1, round((caption.end - caption.start) * fps)))
        for caption in map(captions.unmarked, found)
    ]


def _bars(engine: Path, fps: float, total: int) -> list[otio.Note]:
    file = engine.with_name(BEATS_FILE)
    if not file.is_file():
        return []
    frames = ((number, round(time * fps)) for number, time in enumerate(load_beats(file).bars, 1))
    return [otio.Note(f"Bar {number}", frame) for number, frame in frames if frame < total]


def run(args: argparse.Namespace) -> int:
    _require_options(args)
    project: Path = args.project_dir
    engine = require_engine_file(project)
    film = finished_film(project)
    if not film.is_file():
        raise FileNotFoundError(f"there is no finished film, run `reels render {quoted(project.as_posix())}` first")
    require_ffmpeg()
    if changed := changed_input(project, film, Path.cwd()):
        console.warning(f"timeline: the film is older than {changed}, render it again to export the newest one")
    clip = probe(film)
    total = round(clip.duration * clip.fps)
    spec = film_spec.load_spec(engine) if engine.name == "film.json" else None
    folder = Folder(claim_results(project) / FOLDER)
    folder.path.mkdir(parents=True, exist_ok=True)
    scenes = _scenes(folder, film, _boundaries(spec, film, clip.fps, total), clip.fps)
    total = sum(scene.frames for scene in scenes)
    sounds = _sounds(folder, project, film, total, clip.fps)
    notes = [("Captions", _captions(folder, spec, engine, clip.fps)), ("Markers", _bars(engine, clip.fps, total))]
    name = f"{film.stem}.otio"
    folder.write(name, otio.timeline(film.stem, clip.fps, scenes, sounds, notes))
    if old := sorted(file.name for file in folder.path.iterdir() if file.name not in folder.files):
        console.warning(f"timeline: files of an earlier export are still in {folder.path}: {', '.join(old)}")
    for file in folder.files[:-1]:
        console.wrote(folder.path / file)
    console.provide(folder=str(folder.path), scenes=len(scenes), sound_tracks=len(sounds))
    console.success(f"saved a timeline with {len(scenes)} scenes: {folder.path / name}")
    return 0
