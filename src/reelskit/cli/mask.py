from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.project import mask, mask_notes
from reelskit.project.captions import clock
from reelskit.schema import SpecError

HEADERS = ("caption", "from", "to", "word", "in the film", "time")


def _count(moments: Sequence[mask.Moment]) -> str:
    return "1 moment" if len(moments) == 1 else f"{len(moments)} moments"


def announce(project: Path, words: mask.WordMask | None) -> None:
    """Say before a render how much the film hides, and what it cannot hide."""
    if words is None:
        return
    for note in mask_notes.notes(project):
        console.warning(note)
    console.show(f"Words are masked at {_count(words.read().moments)}, list them with `reels mask {project}`")


def _row(moment: mask.Moment) -> tuple[str, ...]:
    time = "of the word" if moment.exact else "of the whole caption"
    return str(moment.caption), clock(moment.start), clock(moment.end), moment.word, moment.shown, time


def _mask(args: argparse.Namespace) -> int:
    """List what the film hides, without a render. Nothing is changed, so a person can check the list first."""
    project: Path = args.project_dir
    if not (project / "data").is_dir():
        raise FileNotFoundError(f"no such project: {project}")
    words = mask_notes.mask_of(project)
    if words is None:
        path = project / "data" / mask.FILE_NAME
        raise FileNotFoundError(f"no words in {path}, write there what the film hides, for example {mask.EXAMPLE}")
    if problems := words.problems():
        raise SpecError(problems)
    moments = words.read().moments
    console.provide(**asdict(words.rules), moments=list(map(asdict, moments)))
    for note in mask_notes.notes(project):
        console.warning(note)
    if moments:
        console.show(console.table(HEADERS, list(map(_row, moments))), moments=list(map(asdict, moments)))
        console.success(f"words are masked at {_count(moments)}, compare the list with the film")
    return 0


def register(commands: Commands) -> None:
    command = commands.add_parser("mask", help="list where the film hides the words of data/mask.json")
    command.add_argument("project_dir", type=Path, help="project folder with the list data/mask.json")
    command.set_defaults(handler=_mask)
