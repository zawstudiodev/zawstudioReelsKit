"""The ``audiogram`` command: a film of a sound recording with a moving waveform and its captions."""

from __future__ import annotations

import argparse
import json
import os
from math import ceil
from pathlib import Path
from typing import Any

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.film.soundtrack import remaining
from reelskit.film.spec import Audio, load_spec
from reelskit.project import captions, cut_captions
from reelskit.project.backup import write_file
from reelskit.schema import SCHEMA_FIELD, schema_address

FPS = 30
BACKGROUND = "#0B0B0F"
TITLE_SIZE, TITLE_Y = 80, 320
WAVE_Y, WAVE_HEIGHT, CAPTIONS_Y = 720, 360, 1220


def _from_run_folder(file: Path) -> str:
    if not file.is_file():
        raise FileNotFoundError(f"the file does not exist: {file}")
    place = Path(os.path.abspath(file))
    if not place.is_relative_to(Path.cwd()):
        raise ValueError(f"{file} must be in the folder where reels runs, copy it into the project")
    return place.relative_to(Path.cwd()).as_posix()


def _captions(project: Path, recording: Path) -> Path | None:
    """Return the captions of the project, taken from the file next to the recording when it has none."""
    target = project / "data" / captions.FILE_NAME
    if target.is_file():
        return target
    if (found := cut_captions.file_of(recording)) is None:
        return None
    write_file(target, cut_captions.to_text(cut_captions.load(found)).encode())
    console.success(f"captions taken from {found.name}: {target}")
    return target


def _audiogram(args: argparse.Namespace) -> int:
    project: Path = args.project_dir
    if not (project / "data").is_dir():
        raise FileNotFoundError(f"no such project: {project}")
    film = project / "data" / "film.json"
    if film.is_file() and not args.replace:
        raise FileExistsError(f"{film} exists, add --replace to write it again (a copy of the old one stays)")
    sound = _from_run_folder(args.recording)
    seconds = remaining(Audio(sound), Path.cwd())
    duration = round(ceil(seconds * FPS) / FPS, 3)
    title = args.recording.stem if args.title is None else args.title
    content: dict[str, Any] = {
        SCHEMA_FIELD: schema_address(film.name),
        "duration_s": duration,
        "fps": FPS,
        "size": [1080, 1920],
        "background": BACKGROUND,
        "font": args.font,
        "voice": {"file": sound},
        "waveform": {"y": WAVE_Y, "height": WAVE_HEIGHT},
        "scenes": [{"start": 0, "end": duration, "text": title, "size": TITLE_SIZE, "y": TITLE_Y, "fit": True}],
    }
    words = _captions(project, args.recording)
    if words:
        content["captions"] = {"file": Path(os.path.abspath(words)).relative_to(Path.cwd()).as_posix(), "y": CAPTIONS_Y}
    backup = write_file(film, (json.dumps(content, indent=2, ensure_ascii=False) + "\n").encode())
    if backup:
        console.success(f"copy of the old film saved: {backup}")
    load_spec(film)
    console.provide(film=film, duration_s=duration, has_captions=words is not None)
    console.success(f"audiogram of {duration:g} s saved: {film}")
    if not words:
        console.show(
            f"It has no captions. Run `reels captions {project} --from-audio {args.recording}`, then this command "
            "again with --replace."
        )
    console.show(f"Nothing is rendered yet. `reels render {project}` makes the film.")
    return 0


def register(commands: Commands) -> None:
    command = commands.add_parser("audiogram", help="make a film of a sound recording with its waveform and captions")
    command.add_argument("recording", type=Path, help="sound file in the folder where reels runs")
    command.add_argument("project_dir", type=Path, help="project folder that gets data/film.json")
    command.add_argument("--font", required=True, help="font file, or a brand font such as brand.title")
    command.add_argument("--title", help="text above the waveform (default: the name of the recording)")
    command.add_argument("--replace", action="store_true", help="write data/film.json again")
    command.set_defaults(handler=_audiogram)
