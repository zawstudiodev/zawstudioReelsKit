from __future__ import annotations

import argparse
from pathlib import Path

from reelskit.agents import setup
from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.project import workspace


def _setup(args: argparse.Namespace) -> int:
    folder: Path = args.folder
    written = setup.prepare(folder)
    for path in written:
        console.wrote(path)
    work = (folder / workspace.WORK).as_posix()
    console.success(f"the folder is ready: {work} and {len(written)} new files of the kit")
    console.show(f"Next, open a terminal in {folder.resolve().as_posix()} and run `reels init my-film`")
    return 0


def register(commands: Commands) -> None:
    command = commands.add_parser("setup", help="prepare a folder with work/ and the agent skills")
    command.add_argument("folder", type=Path, nargs="?", default=Path("."), help="folder to use (default: this one)")
    command.set_defaults(handler=_setup)
