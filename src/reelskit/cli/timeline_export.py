"""``reels export --timeline``: the film taken apart into files that a video editor can open."""

from __future__ import annotations

import argparse
import os
from dataclasses import replace
from pathlib import Path

from reelskit.cli import checks, console, json_data
from reelskit.cli.arguments import Commands, positive
from reelskit.cli.render import DEFAULT_WORKERS
from reelskit.delivery.picture_folder import replacing_folder
from reelskit.delivery.profiles import QUALITIES, SIZES
from reelskit.delivery.runner import require_ffmpeg
from reelskit.delivery.settings import Choice, Settings, read_json, resolve
from reelskit.film import spec as film
from reelskit.motion import spec as motion
from reelskit.project import edit_export
from reelskit.project.edit_export import Export
from reelskit.standards import FRAME_RATES

FORMATS = ("otio",)
FOLDER_ENDING = ".timeline"


def _load(args: argparse.Namespace, path: Path, settings: Settings) -> motion.MotionSpec | film.FilmSpec:
    if path.name == "motion.json":
        spec = replace(motion.load_spec(path), fps=settings.fps)
        if args.fps or args.quality or "samples" not in read_json(path):
            spec = replace(spec, samples=settings.quality.samples(spec.fps, spec.shutter))
        return spec
    text_film = replace(film.load_spec(path), fps=settings.fps)
    if text_film.composition:
        reason = "HyperFrames makes its picture and sound in one piece"
        raise ValueError(f"a composition has no timeline to export, because {reason}: import the rendered film")
    return text_film


def _show(export: Export, folder: Path, file: str) -> None:
    for note in export.notes:
        console.show(f"Note: {note}.")
    shots = [{"name": shot.name, "from_s": shot.span.start, "duration_s": shot.span.duration} for shot in export.shots]
    tracks = [{"name": track.name, "kind": track.kind.lower(), "clips": len(track.clips)} for track in export.tracks]
    console.provide(folder=folder, shots=shots, tracks=tracks)
    names = ", ".join(track.name for track in export.tracks)
    console.success(f"saved the timeline with {len(shots)} shots and the tracks {names}: {folder / file}")


@console.progress()
def save(args: argparse.Namespace) -> int:
    project: Path = args.project_dir
    path = checks.require_engine_file(project)
    require_ffmpeg()
    settings = resolve(project, Choice(args.fps, args.size, args.quality))
    spec = _load(args, path, settings)
    checks.require_renderable(spec)
    console.show(f"Settings: {settings}", settings=json_data.render_settings(settings))
    for problem in settings.footage_warnings:
        console.warning(problem)
    name = os.path.basename(os.path.abspath(project))
    out: Path = args.out or project / "out" / f"{name}{FOLDER_ENDING}"
    with replacing_folder(out, *edit_export.FILES) as folder:
        if isinstance(spec, film.FilmSpec):
            export = edit_export.save_film(spec, Path.cwd(), folder, settings)
        else:
            finished = project / "out" / f"{name}.mp4"
            workers = args.workers or DEFAULT_WORKERS
            export = edit_export.save_motion(spec, project, finished, folder, settings, workers)
        file = edit_export.save_timeline(name, project, folder, export)
    _show(export, out, file.name)
    return 0


def register(commands: Commands) -> None:
    export = commands.add_parser("export", help="save the film as a timeline with separate files for a video editor")
    export.add_argument("project_dir", type=Path)
    export.add_argument("--timeline", choices=FORMATS, required=True, help="file format: otio is OpenTimelineIO")
    export.add_argument("--out", type=Path, help="folder (default: out/<name>.timeline)")
    export.add_argument("--fps", type=int, choices=FRAME_RATES, help="frame rate (default: project or recommendation)")
    export.add_argument("--size", choices=tuple(SIZES), help="output size (default: project or recommendation)")
    export.add_argument("--quality", choices=tuple(QUALITIES), help="encoder effort and motion blur density")
    export.add_argument("--workers", type=positive, help=f"browsers for motion.json only (default: {DEFAULT_WORKERS})")
    export.set_defaults(handler=save)
