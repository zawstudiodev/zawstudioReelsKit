from __future__ import annotations

import argparse
import shutil
from dataclasses import asdict
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.cli.checks import require_engine_file
from reelskit.film import screen_zoom
from reelskit.film.clip_layout import Window
from reelskit.film.clips import read_source
from reelskit.film.screen_zoom import Recording
from reelskit.film.spec import load_spec
from reelskit.project import click_log, zoom_points
from reelskit.standards import MAX_ZOOM


def _zoomed_clips(project_dir: Path) -> dict[str, list[Window]]:
    path = require_engine_file(project_dir)
    if path.name != "film.json":
        raise ValueError(f"{path.name} has no clips with the fit zoom, only a scene of film.json can have one")
    clips = zoom_points.zoomed_clips(load_spec(path))
    if not clips:
        raise ValueError(f'no clip in {path} has the fit zoom, write "fit": "zoom" next to the file of the recording')
    return clips


def _chosen(clips: dict[str, list[Window]], clip: Path | None, log: Path | None) -> list[str]:
    known = ", ".join(clips)
    if clip is not None:
        files = [file for file in clips if Path(file) == clip]
        if not files:
            raise ValueError(f"no clip {clip} with the fit zoom, use one of: {known}")
        return files
    if log is not None and len(clips) > 1:
        raise ValueError(f"--log belongs to one recording, name it with --clip: {known}")
    return list(clips)


def _require_free(project_dir: Path, files: list[str]) -> None:
    path = zoom_points.path_of(project_dir)
    saved = screen_zoom.load(path)
    if kept := [file for file in files if saved.recording(file)]:
        raise FileExistsError(
            f"{path} already has points for {', '.join(kept)}. Add --replace to make new ones, or name another clip "
            "with --clip"
        )


def _log_of(file: str, given: Path | None) -> Path:
    log = given or Path(file + click_log.ENDING)
    if not log.is_file():
        advice = "name it with --log <file>, or write the points by hand"
        raise FileNotFoundError(f"no such click log: {log}" + ("" if given else f", {advice}"))
    return log


def _found(file: str, log: Path, windows: list[Window], zoom: float | None) -> Recording:
    source = read_source(Path(file).resolve())
    return zoom_points.recording(file, click_log.read(log), windows, source.shape, source.duration, zoom)


def _show(found: list[Recording]) -> None:
    rows = [
        (recording.file, f"{point.time:.2f}", f"{point.x:.3f}", f"{point.y:.3f}", f"{point.zoom:g}")
        for recording in found
        for point in recording.points
    ]
    values = [asdict(recording) for recording in found]
    if rows:
        console.show(console.table(("clip", "second", "x", "y", "zoom"), rows), zoom=values)
    else:
        console.provide(zoom=values)
    for recording in found:
        if not recording.points:
            console.warning(f"no clicks for {recording.file}, only the way of the cursor: write its points by hand")


def _zoom(args: argparse.Namespace) -> int:
    if args.zoom is not None and not 1 <= args.zoom <= MAX_ZOOM:
        raise ValueError(f"--zoom must be from 1 to {MAX_ZOOM:g}, not {args.zoom:g}")
    if shutil.which("ffprobe") is None:
        raise RuntimeError("ffprobe was not found in PATH, it reads the length of the recording")
    clips = _zoomed_clips(args.project_dir)
    files = _chosen(clips, args.clip, args.log)
    if not args.replace:
        _require_free(args.project_dir, files)
    found = [_found(file, _log_of(file, args.log), clips[file], args.zoom) for file in files]
    zoom_points.save(args.project_dir, found)
    _show(found)
    count = sum(len(recording.points) for recording in found)
    points = "1 point" if count == 1 else f"{count} points"
    console.success(f"{points} for the zoom saved in {zoom_points.path_of(args.project_dir)}")
    return 0


def register(commands: Commands) -> None:
    command = commands.add_parser("zoom", help="find the points for the zoom of screen recordings in their click logs")
    command.add_argument("project_dir", type=Path)
    log = f"click log of the recorder (default: the file with {click_log.ENDING} at its end next to the recording)"
    command.add_argument("--log", type=Path, metavar="FILE", help=log)
    command.add_argument("--clip", type=Path, metavar="FILE", help="only this recording (default: all with fit zoom)")
    zoom = "how close the camera goes (default: until usual text of a screen is readable)"
    command.add_argument("--zoom", type=float, metavar="TIMES", help=zoom)
    command.add_argument("--replace", action="store_true", help="replace the points that the clip already has")
    command.set_defaults(handler=_zoom)
