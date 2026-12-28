from __future__ import annotations

import argparse
import math
from dataclasses import replace
from pathlib import Path

from reelskit.cli import console, history
from reelskit.project import caption_edit, caption_snap
from reelskit.project.captions import load
from reelskit.project.config import caption_notes, film_length
from reelskit.standards import CAPTION_LINE_LENGTH, CAPTION_SNAP_LIMIT_S, MIN_WRAP_WIDTH

HEADERS = ("caption", "old time", "new time", "text")
SHOWN_LINES = 10


def _number(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        value = math.nan
    if not math.isfinite(value):
        raise argparse.ArgumentTypeError(f"must be a number such as 0.4, not '{text}'")
    return value


def _moment(text: str) -> float:
    value = _number(text)
    if value < 0:
        raise argparse.ArgumentTypeError(f"must be 0 or more, not '{text}'")
    return value


def _above_zero(text: str) -> float:
    value = _number(text)
    if value <= 0:
        raise argparse.ArgumentTypeError(f"must be more than 0, not '{text}'")
    return value


def _width(value: str) -> int:
    if not value.isdecimal() or int(value) < MIN_WRAP_WIDTH:
        raise argparse.ArgumentTypeError(f"must be {MIN_WRAP_WIDTH} or more characters, not '{value}'")
    return int(value)


def requested(args: argparse.Namespace) -> bool:
    return args.dry_run or any(
        value is not None
        for value in (args.shift, args.scale, args.start, args.merge, args.wrap, args.snap_to_pauses, args.voice)
    )


def _refuse_wrong_options(args: argparse.Namespace) -> None:
    moves = args.shift is not None or args.scale is not None
    if args.start is not None and not moves:
        raise ValueError("--from needs --shift or --scale")
    if args.voice is not None and args.snap_to_pauses is None:
        raise ValueError("--voice needs --snap-to-pauses")
    if not moves and args.merge is None and args.wrap is None and args.snap_to_pauses is None:
        raise ValueError("--dry-run needs --shift, --scale, --merge, --wrap or --snap-to-pauses")
    if args.file is not None:
        changes = "--shift, --scale, --merge, --wrap and --snap-to-pauses"
        raise ValueError(f"{changes} change saved captions: import {args.file} first without them")
    if args.replace:
        raise ValueError("--replace belongs to an import: a change of saved captions always saves a backup")


def _rest(count: int, limit: int | None) -> list[str]:
    return [f"and {count - limit} more"] if limit is not None and count > limit else []


def _warn(notes: list[str], limit: int | None) -> None:
    for note in notes[:limit] + _rest(len(notes), limit):
        console.warning(note)


def _report_problems(problems: list[str], start: float | None) -> int:
    advice = ". When a caption overlaps the one before it, choose an earlier --from, which also moves that end"
    return console.report([*problems, f"nothing was saved{'' if start is None else advice}"], "")


def _load(target: Path) -> caption_edit.Values:
    document = caption_edit.read(target)
    if unknown := caption_edit.unknown_fields(document):
        names = ", ".join(unknown)
        console.warning(f"{target.name} has fields that this version does not know, they stay as they are: {names}")
    return document


def _pauses(args: argparse.Namespace, target: Path) -> tuple[tuple[float, float], ...]:
    voice = caption_snap.film_voice(args.project_dir)
    named = Path(voice.file) if voice else None
    recording = args.voice or named
    if recording is None:
        raise ValueError("no voice recording: name it with --voice FILE, or set voice or audio of the film")
    if not recording.is_file():
        raise FileNotFoundError(f"missing voice recording: {recording}")
    start = voice.start_s if voice and named and recording.resolve() == named.resolve() else 0.0
    length = max((caption.end for caption in load(target)), default=0) + args.snap_to_pauses
    return caption_snap.film_pauses(recording, start, film_length(args.project_dir) or length)


def run(args: argparse.Namespace, target: Path) -> int:
    """Change the saved captions, or only show the whole change with ``--dry-run``."""
    _refuse_wrong_options(args)
    document = _load(target)
    edit = caption_edit.Edit(args.shift or 0.0, args.scale or 1.0, args.start, args.merge, args.wrap)
    if args.snap_to_pauses is not None:
        edit = replace(edit, pauses=_pauses(args, target), limit=args.snap_to_pauses)
    result = caption_edit.apply(document, edit, film_length(args.project_dir))
    limit = None if args.dry_run else SHOWN_LINES
    _warn(result.notes, limit)
    if result.problems:
        return _report_problems(result.problems, args.start)
    if result.breaks is not None:
        moved, kept, total = result.breaks
        console.provide(breaks={"moved": moved, "on_pause": kept, "total": total})
        console.success(f"page breaks moved to a pause: {moved} of {total}, already on one: {kept}")
    rows = caption_edit.changes(document, result.parts, args.wrap is not None)
    values = [dict(zip(("caption", "old_time", "new_time", "text"), row, strict=True)) for row in rows]
    console.provide(changes=values)
    if not rows:
        return console.report([], f"nothing to change in {target}")
    console.show("\n".join([console.table(HEADERS, rows[:limit]), *_rest(len(rows), limit)]), changes=values)
    _warn([f"result: {note}" for note in caption_notes(args.project_dir, result.captions)], limit)
    before, after = len(document["captions"]), len(result.parts)
    change = f"{before} captions became {after}" if after != before else f"{len(rows)} of {before} captions changed"
    if args.dry_run:
        return console.report([], f"{change}, only shown and not saved")
    backup = caption_edit.save(target, document, result.parts)
    console.wrote(backup)
    history.record("captions_saved", args.project_dir, count=after)
    return console.report([], f"{change} in {target}, the old version is in {backup.name}")


def add_options(command: argparse.ArgumentParser) -> None:
    command.add_argument("--shift", type=_number, metavar="SECONDS", help="move the saved captions, -0.4 is earlier")
    command.add_argument("--scale", type=_above_zero, metavar="FACTOR", help="stretch their times, 0.96 is faster")
    command.add_argument("--from", dest="start", type=_moment, metavar="SECOND", help="shift or scale from this moment")
    command.add_argument("--merge", type=_above_zero, metavar="SECONDS", help="join captions shorter than this time")
    command.add_argument(
        "--wrap",
        type=_width,
        nargs="?",
        const=CAPTION_LINE_LENGTH,
        metavar="CHARACTERS",
        help=f"break long captions into two lines of this width, default {CAPTION_LINE_LENGTH}",
    )
    command.add_argument(
        "--snap-to-pauses",
        type=_above_zero,
        nargs="?",
        const=CAPTION_SNAP_LIMIT_S,
        metavar="SECONDS",
        help=f"move page breaks to a pause of the voice at most this far away, default {CAPTION_SNAP_LIMIT_S:g}",
    )
    command.add_argument("--voice", type=Path, metavar="FILE", help="the voice recording for --snap-to-pauses")
    command.add_argument("--dry-run", action="store_true", help="show the change of the captions and save nothing")
