from __future__ import annotations

import argparse
from pathlib import Path

from reelskit.cli import caption_edit, console
from reelskit.project import caption_edit as edits
from reelskit.project import caption_keywords
from reelskit.project.captions import SOUND, clock

HEADERS = ("caption", "time", "words", "reason")


def requested(args: argparse.Namespace) -> bool:
    return any((args.suggest_keywords, args.mark_keywords))


def _refuse_wrong_options(args: argparse.Namespace) -> None:
    if args.file is not None:
        raise ValueError(f"key words come from saved captions: import {args.file} first, then leave it out")
    if args.replace or caption_edit.requested(args):
        raise ValueError("--suggest-keywords and --mark-keywords work alone: change the captions first")


def _rows(captions: list[edits.Values]) -> list[tuple[str, str, str, str]]:
    return [
        (str(number), clock(values["start"]), " ".join(text[word.start : word.end].split()), word.reason)
        for number, values in enumerate(captions, start=1)
        if values.get("kind") != SOUND
        for text in [values["text"]]
        for word in caption_keywords.suggest(text)
    ]


def _marked(values: edits.Values) -> edits.Values:
    return values if values.get("kind") == SOUND else values | {"text": caption_keywords.mark(values["text"])}


def _save_marks(target: Path, document: edits.Values) -> str:
    marked = map(_marked, document["captions"])
    backup = edits.save(target, document, [edits.Part(n, n, values) for n, values in enumerate(marked, start=1)])
    console.wrote(backup)
    return f"in {target}, the old version is in {backup.name}"


def run(args: argparse.Namespace, target: Path) -> int:
    """Show the words that could be key words. Only ``--mark-keywords`` puts the marks into the saved captions."""
    _refuse_wrong_options(args)
    document = caption_edit.load(target)
    rows = _rows(document["captions"])
    values = [dict(zip(HEADERS, row, strict=True)) for row in rows]
    console.provide(keywords=values)
    if not rows:
        return console.report([], f"no key words to suggest in {target}")
    console.show(console.table(HEADERS, rows), keywords=values)
    if args.mark_keywords:
        return console.report([], f"{len(rows)} key words marked {_save_marks(target, document)}")
    return console.report([], f"{len(rows)} key words suggested, nothing was saved")


def add_options(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--suggest-keywords", action="store_true", help="show numbers, names and words in capital letters to mark"
    )
    command.add_argument(
        "--mark-keywords", action="store_true", help="mark the suggested words in data/captions.json as *word*"
    )
