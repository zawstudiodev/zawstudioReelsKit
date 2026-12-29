from __future__ import annotations

import argparse
from dataclasses import asdict
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.cli.columns import printable
from reelskit.project import series, workspace

PLAN_HEADERS = ("No.", "Title", "Status", "Planned", "Project")


def _load(args: argparse.Namespace) -> series.Series:
    return series.load(series.home_of(args.projects_root), args.name)


def _new(args: argparse.Namespace) -> int:
    made = series.create(series.home_of(args.projects_root), args.name, args.theme)
    console.success(f"series created: {made.folder}")
    console.show(
        f"Put the shared files into {made.folder.as_posix()}/{series.SHARED}, as they lie in a project, "
        f"then run `reels init --series {made.name}`."
    )
    return 0


def _plan(args: argparse.Namespace) -> int:
    found = _load(args)
    episodes = [
        {
            "number": episode["number"],
            "title": str(episode.get("title", "")),
            "status": series.status_of(args.projects_root, episode),
            "planned": str(episode.get("planned", "")),
            "project": str(episode.get("project", "")),
        }
        for episode in sorted(found.episodes, key=lambda item: item["number"])
    ]
    if episodes:
        rows = [tuple(printable(str(value)) for value in episode.values()) for episode in episodes]
        console.show(console.table(PLAN_HEADERS, rows), episodes=episodes)
    else:
        console.show(f"The series {found.name} has no episodes yet.", episodes=[])
    return 0


def _check(args: argparse.Namespace) -> int:
    found = _load(args)
    episodes = series.traits(found, args.projects_root)
    console.provide(episodes=[asdict(episode) for episode in episodes])
    unmeasured = [episode.project for episode in episodes if episode.loudness_lufs is None]
    if unmeasured:
        console.warning(printable(f"no loudness without a finished film with sound: {', '.join(unmeasured)}"))
    problems = [printable(problem) for problem in series.differences(episodes)]
    return console.report(problems, f"{len(episodes)} episodes of {found.name} have the same look, sound and length")


def _update(args: argparse.Namespace) -> int:
    found = _load(args)
    changes = series.update(found, args.projects_root, args.include, args.yes)
    console.provide(changes=[asdict(change) for change in changes], written=args.yes)
    if not changes:
        console.show("Every episode has the shared files of the series.")
        return 0
    for change in changes:
        verb = "updated" if args.yes else "would change"
        state = f"kept, {change.held} (--include {change.project} changes it)" if change.held else verb
        console.show(printable(f"{change.project}/{change.file}: {state}"))
    if not args.yes and any(not change.held for change in changes):
        console.show("Nothing was written. Run again with --yes to change these files.")
    return 0


def register(commands: Commands) -> None:
    command = commands.add_parser("series", help="plan films with a shared look and keep them alike")
    actions = command.add_subparsers(dest="series_command", required=True)
    for name, handler, text in (
        ("new", _new, "create a series"),
        ("plan", _plan, "show the episodes with status and planned date"),
        ("check", _check, "report episodes that differ in loudness, colors, fonts or length"),
        ("update", _update, "offer changed shared files to the episodes that are not published"),
    ):
        action = actions.add_parser(name, help=text)
        action.add_argument("name", nargs=None if name == "new" else "?", help="name of the series")
        action.add_argument(
            "--projects-root",
            type=Path,
            default=workspace.PROJECTS,
            help="folder with projects (default: work/projects)",
        )
        action.set_defaults(handler=handler)
        if name == "new":
            action.add_argument("--theme", default="", help="what the series is about")
        if name == "update":
            action.add_argument("--yes", action="store_true", help="write the changes, without it they are only listed")
            action.add_argument(
                "--include", action="append", default=[], metavar="PROJECT", help="also change this kept episode"
            )
