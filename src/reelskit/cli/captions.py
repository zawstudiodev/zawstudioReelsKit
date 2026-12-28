from __future__ import annotations

import argparse
import os
from pathlib import Path

from reelskit.cli import caption_edit, console, history, spoken_captions
from reelskit.cli.arguments import Commands
from reelskit.cli.checks import require_engine_file
from reelskit.delivery.output import replacing
from reelskit.film import spec as film
from reelskit.motion import spec as motion
from reelskit.project import caption_formats, caption_marks, captions, sound_captions
from reelskit.project.config import caption_notes, film_length
from reelskit.project.speakers import speaker_notes
from reelskit.shell import quoted


def _content(kind: str, items: list[captions.Caption], duration: float | None) -> str:
    if kind == "ass":
        return captions.export_ass(items, duration=duration)
    if kind == "txt":
        return captions.transcript(items)
    return captions.export(items, webvtt=kind == "vtt", duration=duration)


def _export(args: argparse.Namespace, items: list[captions.Caption], duration: float | None) -> int:
    project: Path = args.project_dir
    name = os.path.basename(os.path.abspath(project))
    if args.language is not None:
        name += f".{args.language}"
    out = project / "out" / f"{name}.{args.export}"
    content = _content(args.export, items, duration).encode("utf-8")
    if out.is_symlink() or out.parent.resolve() != project.resolve() / "out":
        raise ValueError(f"cannot export through a link: {out}")
    if not args.replace and out.is_file():
        if out.read_bytes() != content:
            raise FileExistsError(f"{out} holds other captions, add --replace to overwrite them")
    else:
        with replacing(out) as temporary:
            temporary.write_bytes(content)
    if args.export in ("srt", "ass") and any(caption.words for caption in items):
        name = "SRT" if args.export == "srt" else "ASS export"
        print(f"Note: {name} cannot hold word times. Use --export vtt to keep them.")
    return console.report([], f"{len(items)} captions exported to {out}")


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
    history.record("captions_saved", args.project_dir, count=len(items))
    summary = f"{len(items)} captions imported to {target}"
    if problems:
        console.success(summary)
    return console.report(problems, summary)


def _captions(args: argparse.Namespace) -> int:
    if args.export and (args.file is not None or args.from_audio is not None):
        raise ValueError("--export uses saved captions, omit the input file and --from-audio")
    if args.export and caption_edit.requested(args):
        raise ValueError("--export cannot be used with a change of saved captions, change the captions first")
    data = args.project_dir / "data"
    if not data.is_dir():
        raise FileNotFoundError(f"no such project: {args.project_dir}")
    spoken_captions.refuse_wrong_options(args)
    if args.suggest_keywords and args.suggest_sounds:
        raise ValueError("choose --suggest-keywords or --suggest-sounds")
    suggests = args.suggest_keywords or args.suggest_sounds
    if suggests and (args.file or args.from_audio or args.export or caption_edit.requested(args)):
        option = "--suggest-keywords" if args.suggest_keywords else "--suggest-sounds"
        raise ValueError(f"{option} changes nothing, use it without a file or another option")
    target: Path = data / captions.FILE_NAME
    if args.suggest_sounds:
        return _suggest_sounds(args.project_dir)
    is_import = args.file is not None or args.from_audio is not None
    if not is_import and not target.is_file():
        command = f"reels captions {quoted(args.project_dir)} <file>"
        raise FileNotFoundError(f"no {target}, import an SRT, WebVTT or ASS file first: {command}")
    if caption_edit.requested(args):
        return caption_edit.run(args, target)
    if args.suggest_keywords:
        return _suggest_keywords(captions.load(target))
    read = _read(args, target)
    if read is None:
        return 1
    items, problems = read
    console.provide(captions=len(items))
    duration = film_length(args.project_dir)
    problems += captions.timing_problems(items, duration)
    written = captions.saved_speakers(target)
    for note in caption_notes(args.project_dir, items) + speaker_notes(items, written, None):
        console.warning(note)
    if args.export and not problems:
        return _export(args, items, duration)
    if args.from_audio is not None or (is_import and not problems):
        return _save(args, target, items, problems)
    return console.report(problems, f"{len(items)} captions have correct times")


def _suggest_keywords(items: list[captions.Caption]) -> int:
    """List words that a person can put between stars. The file stays as it is."""
    found = caption_marks.keywords([item.text for item in items])
    rows = [
        (number, item.start, words) for number, (item, words) in enumerate(zip(items, found, strict=True), 1) if words
    ]
    lines = [f"caption {number} ({captions.clock(start)}): {', '.join(words)}" for number, start, words in rows]
    advice = "Nothing was changed. To mark a word, write it as *word* in data/captions.json."
    suggested = [{"caption": number, "start": start, "words": words} for number, start, words in rows]
    console.show("\n".join([*lines, advice] if lines else ["No key words to suggest."]), keywords=suggested)
    return 0


def _suggest_sounds(project: Path) -> int:
    """List sounds that a person can add as captions. The files stay as they are."""
    engine = require_engine_file(project)
    spec = motion.load_spec(engine) if engine.name == "motion.json" else film.load_spec(engine)
    found = sound_captions.suggestions(spec, Path.cwd())
    lines = [f"{captions.clock(item.at)} {item.text}" for item in found]
    advice = 'Nothing was changed. To show a sound, add a caption with "kind": "sound" to data/captions.json.'
    text = "\n".join([*lines, advice] if lines else ["The project names no music, sound track or cue."])
    console.show(text, sounds=[{"start": item.at, "text": item.text} for item in found])
    return 0


def register(commands: Commands) -> None:
    command = commands.add_parser("captions", help="import, check or export captions, also from a recording")
    command.add_argument("project_dir", type=Path)
    command.add_argument(
        "file", type=Path, nargs="?", help=".srt, .vtt or .ass file (default: check data/captions.json)"
    )
    command.add_argument(
        "--export", choices=("srt", "vtt", "ass", "txt"), help="save checked captions in the project out folder"
    )
    command.add_argument("--replace", action="store_true", help="overwrite other captions on import or export")
    command.add_argument(
        "--suggest-keywords", action="store_true", help="list words that could be marked as *key* words"
    )
    command.add_argument(
        "--suggest-sounds", action="store_true", help="list sounds of the film that captions could describe"
    )
    spoken_captions.add_options(command)
    caption_edit.add_options(command)
    command.set_defaults(handler=_captions)
