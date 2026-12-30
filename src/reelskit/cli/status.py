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
    date_given = args.publish_on is not None
    day = None if not date_given or args.publish_on == "none" else status.parse_date(args.publish_on)
    if args.status is None and not date_given:
        current, day = status.read_status(folder), status.read_publish_on(folder)
        console.provide(owner_status=current, publish_on=day.isoformat() if day else None)
        console.show(f"the status of {name} is {current or 'not set'}")
        if day:
            console.show(f"the publishing date of {name} is {day.isoformat()}")
        return 0
    if date_given:
        saved = status.save_publish_on(folder, day)
        console.provide(publish_on=day.isoformat() if day else None)
        if day:
            console.success(f"saved the publishing date {day.isoformat()}: {saved.as_posix()}")
        else:
            console.success(f"removed the publishing date of {name}")
    if args.status is None:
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
    command.add_argument("--publish-on", metavar="DATE", help="planned publishing date as YYYY-MM-DD, or none")
    command.add_argument(
        "--projects-root", type=Path, default=workspace.PROJECTS, help="folder with projects (default: work/projects)"
    )
    command.set_defaults(handler=_status)
