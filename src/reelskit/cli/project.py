from __future__ import annotations

import argparse
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.delivery.profiles import AUTO, CONTENT, PLATFORMS
from reelskit.project import workspace
from reelskit.project.config import check_project
from reelskit.project.scaffold import scaffold


def _init(args: argparse.Namespace) -> int:
    root: Path | None = args.projects_root
    target = scaffold(root or workspace.PROJECTS, args.slug, args.content, args.platform)
    if root is None:
        workspace.prepare(Path.cwd())
    console.success(f"project created: {target}")
    print("Next step: fill in brief.md and data/reel.json, then run `reels check`.")
    return 0


def _check(args: argparse.Namespace) -> int:
    return console.report(check_project(args.project_dir), "configuration and margins are valid")


def register(commands: Commands) -> None:
    init = commands.add_parser("init", help="create a new reel project")
    init.add_argument("slug", help="folder name, e.g. summer-in-gdansk")
    init.add_argument("--projects-root", type=Path, help="folder with projects (default: work/projects)")
    init.add_argument("--content", choices=(AUTO, *CONTENT), default=AUTO, help="kind of film, see `reels profiles`")
    init.add_argument("--platform", choices=tuple(PLATFORMS), default="all", help="where the film will be published")
    init.set_defaults(handler=_init)

    check = commands.add_parser("check", help="check the configuration and margins of a project")
    check.add_argument("project_dir", type=Path)
    check.set_defaults(handler=_check)
