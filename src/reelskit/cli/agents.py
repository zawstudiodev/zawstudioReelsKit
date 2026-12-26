from __future__ import annotations

import argparse
from pathlib import Path

from reelskit.agents.skills import read_skills, repository_root, skills_folder
from reelskit.agents.sync import TARGETS, sync
from reelskit.cli import console
from reelskit.cli.arguments import Commands


def _list(_: argparse.Namespace) -> int:
    skills, problems = read_skills(skills_folder(Path.cwd()))
    table = console.table(("Skill", "Description"), [(skill.name, skill.description[:70]) for skill in skills])
    console.show(table, skills=skills)
    return console.report(problems, f"{len(skills)} skills")


def copy_skills(agent: str, folder: Path) -> None:
    """Copy the skills to the folder of an agent: in the clone that holds ``folder``, or in ``folder`` itself."""
    result = sync(agent, repository_root(folder) or folder, skills_folder(folder))
    for destination in result.copied:
        console.success(f"copied: {destination}")
    for destination in result.removed:
        console.success(f"removed: {destination}")
    if not result.copied:
        console.success(f"{agent} reads .agents/skills directly, nothing to copy")


def _sync(args: argparse.Namespace) -> int:
    copy_skills(args.agent, Path.cwd())
    return 0


def register(commands: Commands) -> None:
    group = commands.add_parser("skills", help="agent skills").add_subparsers(dest="action", required=True)
    group.add_parser("list", help="show the skills of the kit").set_defaults(handler=_list)
    copy = group.add_parser("sync", help="copy the skills to the folder that an agent reads here")
    copy.add_argument("--agent", default="claude-code", choices=sorted(TARGETS))
    copy.set_defaults(handler=_sync)
