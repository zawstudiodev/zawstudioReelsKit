from __future__ import annotations

import argparse
from datetime import UTC, datetime
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.cli.columns import printable
from reelskit.project import overview, schedule, status, workspace
from reelskit.schema import SpecError

OUTPUT = workspace.WORK / "calendar.ics"


def _calendar(args: argparse.Namespace) -> int:
    root: Path = args.projects_root
    if not root.is_dir():
        raise FileNotFoundError(f"no such projects folder: {root.as_posix()}")
    if args.out.suffix.lower() != ".ics":
        raise ValueError(f"the calendar file must end with .ics: {args.out.as_posix()}")
    planned = []
    for folder in sorted(root.iterdir()):
        if not overview.is_project(folder):
            continue
        try:
            day = status.read_publish_on(folder)
            if day is not None:
                planned.append(schedule.Planned(folder.name, day, status.read_status(folder)))
        except (SpecError, ValueError, OSError) as error:
            console.warning(f"the calendar leaves out {printable(folder.name)}, {error}")
    console.provide(dates=[{"name": item.name, "publish_on": item.day.isoformat()} for item in planned])
    if not planned:
        console.warning("no project has a publishing date, add one with reels status NAME --publish-on YYYY-MM-DD")
        return 0
    path: Path = args.out
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(schedule.calendar_text(planned, datetime.now(UTC)).encode())
    console.success(f"saved a calendar with {len(planned)} publishing dates: {path.as_posix()}")
    return 0


def register(commands: Commands) -> None:
    command = commands.add_parser("calendar", help="save the publishing dates of all projects as an .ics file")
    command.add_argument("--out", type=Path, default=OUTPUT, help="file to write (default: work/calendar.ics)")
    command.add_argument(
        "--projects-root", type=Path, default=workspace.PROJECTS, help="folder with projects (default: work/projects)"
    )
    command.set_defaults(handler=_calendar)
