from __future__ import annotations

import argparse
from dataclasses import asdict
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.cli.columns import printable
from reelskit.project import caption_search, workspace
from reelskit.project.captions import clock

HEADERS = ("Project", "Where", "Time", "Line")


def _search(args: argparse.Namespace) -> int:
    home: Path = args.projects_root
    found = caption_search.search(home, args.text)
    for name, reason in found.unreadable:
        console.warning(printable(f"not all texts of {name} are searched: {reason}"))
    if found.matches:
        rows = [
            (
                printable(match.project),
                printable(match.source),
                "" if match.start is None else clock(match.start),
                printable(" ".join(match.text.split())),
            )
            for match in found.matches
        ]
        console.show(console.table(HEADERS, rows), matches=[asdict(match) for match in found.matches])
        return 0
    console.provide(matches=[])
    if found.projects:
        console.show(
            f"No caption, script or post text holds this text, searched {found.projects} in {home.as_posix()}."
        )
    else:
        console.show(f"No projects to search in {home.as_posix()}.")
    return 0


def register(commands: Commands) -> None:
    command = commands.add_parser("search", help="find a text in the captions, scripts and post texts of all projects")
    command.add_argument("text", metavar="TEXT", help="words to find, upper and lower case count as the same")
    command.add_argument(
        "--projects-root", type=Path, default=workspace.PROJECTS, help="folder with projects (default: work/projects)"
    )
    command.set_defaults(handler=_search)
