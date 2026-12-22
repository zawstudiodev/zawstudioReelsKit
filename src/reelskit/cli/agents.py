from __future__ import annotations

import argparse
from pathlib import Path

from reelskit.agents.skills import discover
from reelskit.agents.sync import TARGETS, sync
from reelskit.cli import console
from reelskit.cli.arguments import Commands


def _list(_: argparse.Namespace) -> int:
    skills, problems = discover(Path.cwd())
    print(console.table(("Skill", "Description"), [(skill.name, skill.description[:70]) for skill in skills]))
    return console.report(problems, f"{len(skills)} skills")


def _sync(args: argparse.Namespace) -> int:
    copied = sync(args.agent, Path.cwd())
    for destination in copied:
        console.success(f"copied: {destination}")
    if not copied:
        console.success(f"{args.agent} reads .agents/skills directly, nothing to copy")
    return 0


def register(commands: Commands) -> None:
    group = commands.add_parser("skills", help="agent skills").add_subparsers(dest="action", required=True)
    group.add_parser("list", help="show the skills in .agents/skills").set_defaults(handler=_list)
    copy = group.add_parser("sync", help="copy the skills to the folder of an agent")
    copy.add_argument("--agent", default="claude-code", choices=sorted(TARGETS))
    copy.set_defaults(handler=_sync)
