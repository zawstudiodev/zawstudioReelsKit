"""Takes a film apart for a video editor: its shots, texts, captions and sound in one folder, and a timeline of them."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from itertools import pairwise
from pathlib import Path

from reelskit.delivery import otio
from reelskit.delivery.freshness import changed_input
from reelskit.delivery.otio import AUDIO, Clip, EditTimeline, Marker, Track
from reelskit.delivery.settings import Settings
from reelskit.delivery.timing import Span, first_frame
from reelskit.film import layers
from reelskit.film.spec import FilmSpec, Scene
from reelskit.motion import render as motion_render
from reelskit.motion.camera import Camera
from reelskit.motion.overlay import OVERLAYS, is_transparent
from reelskit.motion.spec import MotionSpec
from reelskit.motion.timeline import load_sequence
from reelskit.project import captions
from reelskit.project.beats import FILE_NAME as BEATS_FILE
from reelskit.project.subtitles import subrip
from reelskit.project.timeline import found_changes, load_beats, project_sound

SEQUENCE_FILE = "timeline.json"
SOUND_FILE, CAPTIONS_FILE, SUBTITLES_FILE = "sound.wav", "captions.mov", "captions.srt"
FILES = (f"*{otio.ENDING}", "shot-*.mp4", "shot-*.mov", "titles-*.mov", SOUND_FILE, CAPTIONS_FILE, SUBTITLES_FILE)
BACKGROUND, OPENING = "background", "opening"
LAYER = OVERLAYS["mov"]
BAR_COLOR = "CYAN"


@dataclass(frozen=True, slots=True)
class Shot:
    name: str
    span: Span


@dataclass(slots=True)
class Export:
    """What the folder holds. ``scenes`` are the first frames of the scenes, and notes tell what an editor must know."""

    shots: list[Shot]
    scenes: list[tuple[str, int]]
    tracks: list[Track] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def split(names: Mapping[int, str], frames: int, fps: int) -> list[Shot]:
    """Cut a film at the named frames. The part before the first name is called the opening."""
    known = {0: OPENING} | {frame: name for frame, name in sorted(names.items()) if 0 <= frame < frames}
    return [Shot(known[first], Span(first, last, fps)) for first, last in pairwise([*sorted(known), frames])]


def _numbered(spec: FilmSpec) -> list[tuple[str, Scene]]:
    return [(f"scene {number}", scene) for number, scene in enumerate(spec.scenes, start=1)]


def film_shots(spec: FilmSpec) -> list[Shot]:
    """Cut the picture behind the texts wherever a clip starts or ends. The topmost clip gives a shot its name."""
    clips = [(name, scene.frames(spec.fps)) for name, scene in _numbered(spec) if scene.clip]
    edges = {0, *(edge for _, shown in clips for edge in (shown.start, shown.stop))}
    names = {edge: next((name for name, shown in reversed(clips) if edge in shown), BACKGROUND) for edge in edges}
    return split(names, round(spec.duration_s * spec.fps), spec.fps)


def motion_shots(spec: MotionSpec, project: Path, film: Path) -> tuple[list[Shot], str]:
    """Cut an animated film at the parts of its sequence, or at the scene changes of its finished file."""
    sequence = project / "data" / SEQUENCE_FILE
    if sequence.is_file():
        starts = {first_frame(part.start, spec.fps): name for name, part in load_sequence(sequence).parts.items()}
        return split(starts, spec.frames, spec.fps), f"at the parts of {SEQUENCE_FILE}"
    if film.is_file() and changed_input(project, film, Path.cwd()) is None:
        changes = [first_frame(second, spec.fps) for second in found_changes(film)]
        starts = {frame: f"shot {number}" for number, frame in enumerate(sorted({0, *changes}), start=1)}
        return split(starts, spec.frames, spec.fps), f"at the scene changes of {film.name}"
    return split({0: "film"}, spec.frames, spec.fps), ""


def _picture_track(shots: list[Shot], files: list[Path]) -> Track:
    clips = (
        Clip(shot.name, file.name, shot.span.first, len(shot.span.frames), len(shot.span.frames))
        for shot, file in zip(shots, files, strict=True)
    )
    return Track("Picture", tuple(clips))


def _save_titles(spec: FilmSpec, root: Path, folder: Path, settings: Settings) -> list[Track]:
    """Save the texts of every scene. Scenes that overlap get tracks of their own, the later one on top."""
    clips: list[Clip] = []
    for name, scene in _numbered(spec):
        if not layers.has_texts(scene) or not scene.frames(spec.fps):
            continue
        film, offset = layers.title_film(spec, scene)
        file = folder / f"titles-{len(clips) + 1:02}.mov"
        layers.save_texts(film, root, file, settings.size, settings.quality, LAYER)
        frames = round(film.duration_s * film.fps)
        clips.append(Clip(name, file.name, offset, frames, frames))
    tracks = otio.lanes(clips)
    names = (f"Titles {number}" if len(tracks) > 1 else "Titles" for number in range(1, len(tracks) + 1))
    return [Track(name, lane) for name, lane in zip(names, tracks, strict=True)]


def _save_captions(spec: FilmSpec, root: Path, folder: Path, settings: Settings) -> list[Track]:
    film = layers.caption_film(spec, root)
    if not film.scenes:
        return []
    layers.save_texts(film, root, folder / CAPTIONS_FILE, settings.size, settings.quality, LAYER)
    length = round(film.duration_s * film.fps)
    shown = [(" ".join(scene.text.split()), scene.frames(film.fps)) for scene in film.scenes]
    clips = (Clip(text, CAPTIONS_FILE, at.start, len(at), length, at.start) for text, at in shown if at)
    return [Track("Captions", tuple(clips))]


def _save_subtitles(file: Path, folder: Path) -> None:
    if file.is_file() and (found := captions.load(file)):
        (folder / SUBTITLES_FILE).write_text(subrip(found), encoding="utf-8")


def _save_sound(spec: MotionSpec | FilmSpec, root: Path, folder: Path, frames: int) -> list[Track]:
    project_sound(spec, root, folder / SOUND_FILE)
    return [Track("Sound", (Clip("sound", SOUND_FILE, 0, frames, frames),), AUDIO)]


def save_film(spec: FilmSpec, root: Path, folder: Path, settings: Settings) -> Export:
    """Save a text film: the picture behind the texts, the texts of each scene, the captions and the sound."""
    export = Export(film_shots(spec), [(name, scene.frames(spec.fps).start) for name, scene in _numbered(spec)])
    files = [folder / f"shot-{number:02}.mp4" for number, _ in enumerate(export.shots, start=1)]
    layers.save_pictures(spec, root, [shot.span for shot in export.shots], files, settings.size, settings.quality)
    export.tracks = [_picture_track(export.shots, files), *_save_titles(spec, root, folder, settings)]
    if spec.captions is not None:
        export.tracks += _save_captions(spec, root, folder, settings)
        _save_subtitles(root / spec.captions.file, folder)
    if spec.sounds or any(scene.clip and scene.clip.volume for scene in spec.scenes):
        export.tracks += _save_sound(spec, root, folder, round(spec.duration_s * spec.fps))
    else:
        export.notes.append("the film has no sound of its own, so the plain tone of a render was left out")
    return export


def _transparent_shots(spec: MotionSpec, root: Path, shots: list[Shot]) -> list[bool]:
    def look(camera: Camera) -> list[bool]:
        camera.keep_transparency()
        return [is_transparent(camera, shot.span) for shot in shots]

    return motion_render.survey(spec, root, look)


def _save_shots(
    spec: MotionSpec, root: Path, folder: Path, settings: Settings, workers: int, export: Export
) -> list[Path]:
    files = []
    silent, transparent = replace(spec, score=None), _transparent_shots(spec, root, export.shots)
    for number, (shot, is_layer) in enumerate(zip(export.shots, transparent, strict=True), start=1):
        overlay = LAYER if is_layer else None
        files.append(folder / f"shot-{number:02}{overlay.ending if overlay else '.mp4'}")
        motion_render.render(
            silent,
            root,
            files[-1],
            size=settings.size,
            quality=settings.quality,
            workers=workers,
            span=shot.span,
            overlay=overlay,
        )
    if any(transparent):
        export.notes.append("the page has no solid background, so its shots are transparent: put a picture under them")
    return files


def save_motion(spec: MotionSpec, project: Path, film: Path, folder: Path, settings: Settings, workers: int) -> Export:
    """Save an animated film: its shots with their texts, because the page draws both, and the sound."""
    root = Path.cwd()
    shots, reason = motion_shots(spec, project, film)
    advice = f"name its parts in data/{SEQUENCE_FILE} or run `reels render` first"
    note = f"the film was cut {reason}" if reason else f"the film stays in one shot: {advice}"
    export = Export(shots, [(shot.name, shot.span.first) for shot in shots], notes=[note])
    export.tracks = [_picture_track(shots, _save_shots(spec, root, folder, settings, workers, export))]
    _save_subtitles(project / "data" / captions.FILE_NAME, folder)
    if spec.score is not None:
        export.tracks += _save_sound(spec, root, folder, spec.frames)
    return export


def markers(scenes: list[tuple[str, int]], project: Path, frames: int, fps: int) -> tuple[Marker, ...]:
    """Mark the start of every scene and the first beat of every bar."""
    beats = project / "data" / BEATS_FILE
    bars = [first_frame(second, fps) for second in load_beats(beats).bars] if beats.is_file() else []
    found = [Marker(name, frame) for name, frame in scenes]
    found += [Marker(f"bar {number}", bar, BAR_COLOR) for number, bar in enumerate(bars, start=1) if bar < frames]
    return tuple(found)


def save_timeline(name: str, project: Path, folder: Path, export: Export) -> Path:
    span = export.shots[-1].span
    found = markers(export.scenes, project, span.last, span.fps)
    return otio.save(EditTimeline(name, span.fps, tuple(export.tracks), found), folder)
