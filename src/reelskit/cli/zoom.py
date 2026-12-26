from __future__ import annotations

import argparse
import shutil
from dataclasses import asdict
from pathlib import Path

from reelskit.cli import console, guided_clips
from reelskit.cli.arguments import Commands
from reelskit.film import screen_zoom
from reelskit.film.clips import read_source
from reelskit.film.guide_files import ZOOM
from reelskit.film.screen_zoom import Recording
from reelskit.project import click_log, zoom_points
from reelskit.project.guided_clips import Use, path_of, save
from reelskit.standards import MAX_ZOOM


def _chosen(clips: dict[str, list[Use]], clip: Path | None, log: Path | None) -> list[str]:
    if clip is None and log is not None and len(clips) > 1:
        raise ValueError(f"--log belongs to one recording, name it with --clip: {', '.join(clips)}")
    return guided_clips.choose(clips, clip, ZOOM)


def _log_of(file: str, given: Path | None) -> Path:
    log = given or Path(file + click_log.ENDING)
    if not log.is_file():
        advice = "name it with --log <file>, or write the points by hand"
        raise FileNotFoundError(f"no such click log: {log}" + ("" if given else f", {advice}"))
    return log


def _found(file: str, log: Path, uses: list[Use], zoom: float | None) -> Recording:
    source = read_source(Path(file).resolve())
    windows = [window for use in uses for window in use.windows]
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
    clips = guided_clips.find(args.project_dir, ZOOM)
    files = _chosen(clips, args.clip, args.log)
    path = path_of(args.project_dir, ZOOM)
    if not args.replace:
        guided_clips.require_free(path, screen_zoom.load(path).clips, files)
    found = [_found(file, _log_of(file, args.log), clips[file], args.zoom) for file in files]
    save(path, screen_zoom.load(path).clips, found)
    _show(found)
    console.success(f"{guided_clips.count(found)} for the zoom saved in {path}")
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
