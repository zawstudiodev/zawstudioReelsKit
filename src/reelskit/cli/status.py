from __future__ import annotations

import argparse
from pathlib import Path

from reelskit.cli import console, history
from reelskit.cli.arguments import Commands
from reelskit.cli.columns import printable
from reelskit.project import overview, status, workspace


def _folder(name: Path, root: Path) -> Path:
    """Find a project by its name in the projects folder, or by its own folder."""
    for folder in (root / name, name):
        if overview.is_project(folder):
            return folder
    raise ValueError(f"no such project: {name.as_posix()}")


def _status(args: argparse.Namespace) -> int:
    folder = _folder(args.project_dir, args.projects_root)
    name = printable(folder.resolve().name)
    if args.status is None:
        current = status.read_status(folder)
        console.provide(owner_status=current)
        console.show(f"the status of {name} is {current or 'not set'}")
        return 0
    path = status.save_status(folder, args.status)
    if args.status == "approved":
        history.record("project_approved", folder)
    console.provide(owner_status=args.status)
    console.success(f"saved the status {args.status}: {path.as_posix()}")
    return 0


def register(commands: Commands) -> None:
    command = commands.add_parser("status", help="show or set whether a project is a draft, approved or published")
    command.add_argument("project_dir", type=Path, metavar="name", help="name or folder of the project")
    command.add_argument("status", nargs="?", choices=status.OWNER_STATUSES, help="new status, without it show it")
    command.add_argument(
        "--projects-root", type=Path, default=workspace.PROJECTS, help="folder with projects (default: work/projects)"
    )
    command.set_defaults(handler=_status)
