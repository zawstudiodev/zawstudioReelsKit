"""The ``results`` command: views of published films next to facts about them."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import asdict, replace
from pathlib import Path

from reelskit.cli import console, json_output, quiet
from reelskit.cli.arguments import Commands
from reelskit.cli.columns import printable, shorten
from reelskit.project import film_results, workspace
from reelskit.standards import RESULTS_MIN_FILMS

HEADERS = ("Project", "Platform", "Views", "Watch s", "Shares", "Length s", "Text at s", "Scenes", "BPM")
NAME_WIDTH = 32


def _asked(row: film_results.Row, choices: Sequence[str]) -> str:
    if json_output.active() is not None or quiet.active():
        return ""
    console.show(f'Which project is "{printable(row.title or row.link)}" on {row.platform}?')
    for number, name in enumerate(choices, 1):
        console.show(f"  {number}) {printable(name)}")
    try:
        answer = input("Number, or Enter for none: ").strip()
    except EOFError:
        print(flush=True)
        return ""
    return choices[int(answer) - 1] if answer in map(str, range(1, len(choices) + 1)) else ""


def _import(args: argparse.Namespace) -> int:
    file: Path = args.file
    if not file.is_file():
        raise FileNotFoundError(f"no such file: {file}")
    if not (Path.cwd() / workspace.WORK).is_dir():
        raise FileNotFoundError("there is no work folder here, run reels in the folder of your workspace")
    chosen = dict(item.partition("=")[::2] for item in args.column)
    names = film_results.projects()
    rows = film_results.read_export(file, args.platform, chosen)
    rows = film_results.apply_matches(rows, args.match, names)
    stored = film_results.load()
    matched = []
    for row in rows:
        project = row.project or film_results.known(row, stored)
        if not project:
            same, near = film_results.candidates(row, names)
            project = same or (_asked(row, near) if near else "")
        matched.append(replace(row, project=project))
    film_results.save(matched)
    console.wrote(film_results.STORE)
    if missing := [row for row in matched if not row.project]:
        console.show("No project for these videos, name one with --match TITLE=PROJECT:")
        for row in missing:
            console.show(f"  {printable(row.title or row.link)}")
    console.provide(imported=len(matched), without_project=len(missing))
    console.success(f"imported {len(matched)} videos, {len(matched) - len(missing)} with a project")
    return 0


def _number(value: float | None) -> str:
    return "-" if value is None else f"{round(value, 1):g}" if isinstance(value, float) else str(value)


def _report(_: argparse.Namespace) -> int:
    rows = film_results.load()
    if not rows:
        console.show("There are no results yet. Import a file first: reels results import FILE")
        console.provide(videos=[])
        return 0
    shown = sorted((row for row in rows if row.project), key=lambda row: -row.views)
    found = {name: film_results.facts(name) for name in {row.project for row in shown}}
    table = []
    for row in shown:
        film = found[row.project]
        values = (row.views, row.watch_s, row.shares, film.length_s, film.first_text_s, film.scenes, film.bpm)
        table.append((shorten(printable(row.project), NAME_WIDTH), row.platform, *map(_number, values)))
    if table:
        console.show(console.table(HEADERS, table))
    if unmatched := len(rows) - len(shown):
        console.show(f"Videos without a project, not shown: {unmatched}")
    if len(found) < RESULTS_MIN_FILMS:
        console.show(
            f"Too few films for a conclusion: {len(found)} with results, at least {RESULTS_MIN_FILMS} are needed."
        )
    console.show("These numbers stand side by side. They do not show what caused them.")
    console.provide(videos=[asdict(row) | asdict(found[row.project]) for row in shown], films=len(found))
    return 0


def register(commands: Commands) -> None:
    results = commands.add_parser("results", help="views of your published films next to facts about them")
    results.set_defaults(handler=_report)
    actions = results.add_subparsers(dest="action")
    add = actions.add_parser("import", help="read a CSV file that a platform exported")
    add.add_argument("file", type=Path, help="CSV file with the title or link and the views of each video")
    add.add_argument("--platform", help="name of the platform, when the links do not say it")
    add.add_argument(
        "--match", action="append", default=[], metavar="TITLE=PROJECT", help="name the project of a video, repeatable"
    )
    add.add_argument(
        "--column", action="append", default=[], metavar="NAME=HEADER", help="name the header of a column, repeatable"
    )
    add.set_defaults(handler=_import)
