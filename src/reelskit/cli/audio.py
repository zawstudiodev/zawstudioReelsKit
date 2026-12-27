"""The ``audio`` command: the sound of a finished film without its picture."""

from __future__ import annotations

import argparse
from pathlib import Path

from reelskit.cli import checks, console
from reelskit.cli.arguments import Commands
from reelskit.delivery.file_type import require_type
from reelskit.delivery.output import replacing
from reelskit.project.results import claim_results, project_name
from reelskit.sound.extract import FORMATS, save_sound


def _kind(chosen: str | None, out: Path | None) -> str:
    """Return the chosen format. Without one, the ending of ``--out`` decides."""
    if chosen:
        return chosen
    ending = out.suffix.lower().removeprefix(".") if out else ""
    return ending if ending in FORMATS else FORMATS[0]


def _audio(args: argparse.Namespace) -> int:
    project: Path = args.project_dir
    checks.require_engine_file(project)
    film = checks.find_film(project)
    kind = _kind(args.format, args.out)
    out: Path = args.out or claim_results(project) / f"{project_name(project)}.{kind}"
    require_type(out, f".{kind}")
    with replacing(out) as target:
        save_sound(film, target, kind)
    console.provide(project=project, film_file=film)
    console.success(f"saved the sound of the finished film: {out}")
    return 0


def register(commands: Commands) -> None:
    audio = commands.add_parser("audio", help="save only the sound of a finished film as WAV or M4A")
    audio.add_argument("project_dir", type=Path)
    audio.add_argument("--format", choices=FORMATS, help="file format (default: the ending of --out, or wav)")
    audio.add_argument("--out", type=Path, help="output file (default: out/<name> with the ending)")
    audio.set_defaults(handler=_audio)
