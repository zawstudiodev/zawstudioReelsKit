from __future__ import annotations

import argparse
from collections.abc import Mapping
from contextlib import suppress
from pathlib import Path

from reelskit.cli import caption_edit, caption_keywords, caption_sounds, console
from reelskit.cli.arguments import Commands
from reelskit.project import caption_formats, captions, sound_captions, speaker_names
from reelskit.project.config import caption_notes, film_length
from reelskit.project.speaker_notes import speaker_notes
from reelskit.project.speakers import Speaker
from reelskit.schema import SpecError


def _known_speakers(target: Path) -> Mapping[str, Speaker]:
    """Return the people in the saved captions. A new import gives them the same colors again."""
    with suppress(SpecError, FileNotFoundError):
        return captions.load_file(target).speakers
    return {}


def _import(source: Path, target: Path) -> tuple[captions.CaptionFile, list[str]]:
    text, encoding = captions.decode(source.read_bytes())
    if encoding != "UTF-8":
        print(f"Note: {source.name} was read as {encoding}. Check the special characters.")
    items, problems = caption_formats.parse(text, source.suffix)
    named = sound_captions.with_kinds(speaker_names.read_names(items))
    return speaker_names.with_keys(named, _known_speakers(target)), problems


def _save(target: Path, file: captions.CaptionFile, *, replace: bool) -> None:
    if not replace and target.is_file() and captions.load_file(target) != file:
        raise FileExistsError(f"{target} holds other captions, add --replace to overwrite them")
    captions.save(target, list(file.captions), file.speakers)


def _captions(args: argparse.Namespace) -> int:
    data = args.project_dir / "data"
    if not data.is_dir():
        raise FileNotFoundError(f"no such project: {args.project_dir}")
    if caption_sounds.requested(args):
        return caption_sounds.run(args)
    target: Path = data / captions.FILE_NAME
    source: Path | None = args.file
    if source is None and not target.is_file():
        command = f"reels captions {args.project_dir} <file>"
        raise FileNotFoundError(f"no {target}, import an SRT, WebVTT or ASS file first: {command}")
    if caption_keywords.requested(args):
        return caption_keywords.run(args, target)
    if caption_edit.requested(args):
        return caption_edit.run(args, target)
    file, problems = _import(source, target) if source else (captions.load_file(target), [])
    items = list(file.captions)
    if file.speakers:
        print(f"Note: {speaker_names.summary(file)}.")
    console.provide(captions=len(items))
    problems = problems or captions.text_problems(items)
    problems += captions.timing_problems(items, film_length(args.project_dir))
    for note in caption_notes(args.project_dir, items) + speaker_notes(args.project_dir, file.speakers):
        console.warning(note)
    if source is not None and not problems:
        _save(target, file, replace=args.replace)
        return console.report([], f"{len(items)} captions imported to {target}")
    return console.report(problems, f"{len(items)} captions have correct times")


def register(commands: Commands) -> None:
    command = commands.add_parser("captions", help="import captions from a file and check their timing")
    command.add_argument("project_dir", type=Path)
    command.add_argument(
        "file", type=Path, nargs="?", help=".srt, .vtt or .ass file (default: check data/captions.json)"
    )
    command.add_argument("--replace", action="store_true", help="overwrite other captions in data/captions.json")
    caption_edit.add_options(command)
    caption_keywords.add_options(command)
    caption_sounds.add_options(command)
    command.set_defaults(handler=_captions)
