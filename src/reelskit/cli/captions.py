from __future__ import annotations

import argparse
from pathlib import Path

from reelskit.cli import caption_edit, console, spoken_captions
from reelskit.cli.arguments import Commands
from reelskit.project import caption_formats, captions
from reelskit.project.config import caption_notes, film_length
from reelskit.shell import quoted


def _read_file(source: Path) -> caption_formats.Parsed:
    text, encoding = captions.decode(source.read_bytes())
    if encoding != "UTF-8":
        print(f"Note: {source.name} was read as {encoding}. Check the special characters.")
    return caption_formats.parse(text, source.suffix)


def _read(args: argparse.Namespace, target: Path) -> caption_formats.Parsed | None:
    """Return the chosen captions and the problems of their source, or None when a speech model was refused."""
    if args.from_audio is not None:
        heard = spoken_captions.listen(args, target)
        return None if heard is None else (heard, [])
    if args.file is not None:
        return _read_file(args.file)
    items = captions.load(target)
    return items, captions.text_problems(items)


def _save(args: argparse.Namespace, target: Path, items: list[captions.Caption], problems: list[str]) -> int:
    if not args.replace and target.is_file() and captions.load(target) != items:
        raise FileExistsError(f"{target} holds other captions, add --replace to overwrite them")
    if backup := captions.save(target, items):
        console.success(f"copy of the old captions saved: {backup}")
    summary = f"{len(items)} captions imported to {target}"
    if problems:
        console.success(summary)
    return console.report(problems, summary)


def _captions(args: argparse.Namespace) -> int:
    data = args.project_dir / "data"
    if not data.is_dir():
        raise FileNotFoundError(f"no such project: {args.project_dir}")
    spoken_captions.refuse_wrong_options(args)
    target: Path = data / captions.FILE_NAME
    is_import = args.file is not None or args.from_audio is not None
    if not is_import and not target.is_file():
        command = f"reels captions {quoted(args.project_dir)} <file>"
        raise FileNotFoundError(f"no {target}, import an SRT, WebVTT or ASS file first: {command}")
    if caption_edit.requested(args):
        return caption_edit.run(args, target)
    read = _read(args, target)
    if read is None:
        return 1
    items, problems = read
    console.provide(captions=len(items))
    problems += captions.timing_problems(items, film_length(args.project_dir))
    for note in caption_notes(args.project_dir, items):
        console.warning(note)
    if args.from_audio is not None or (is_import and not problems):
        return _save(args, target, items, problems)
    return console.report(problems, f"{len(items)} captions have correct times")


def register(commands: Commands) -> None:
    command = commands.add_parser("captions", help="import captions from a file or a recording and check their timing")
    command.add_argument("project_dir", type=Path)
    command.add_argument(
        "file", type=Path, nargs="?", help=".srt, .vtt or .ass file (default: check data/captions.json)"
    )
    command.add_argument("--replace", action="store_true", help="overwrite other captions in data/captions.json")
    spoken_captions.add_options(command)
    caption_edit.add_options(command)
    command.set_defaults(handler=_captions)
