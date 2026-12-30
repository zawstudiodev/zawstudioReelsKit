from __future__ import annotations

import argparse
from pathlib import Path

from reelskit.agents.skills import SKILLS_DIR, discover, require_repository
from reelskit.agents.sync import TARGETS, copy_state, detect, sync
from reelskit.cli import console
from reelskit.cli.arguments import Commands


def _list(_: argparse.Namespace) -> int:
    root = require_repository("reels skills list", Path.cwd(), setup_is_enough=True)
    skills, problems = discover(root)
    folders = {skill.name: copy_state(skill, root) for skill in skills}
    rows = [(skill.name, ", ".join(folders[skill.name]), skill.description[:70]) for skill in skills]
    console.show(console.table(("Skill", "Installed in", "Description"), rows), skills=skills)
    console.provide(installed_in=folders)
    direct = [agent for agent, folder in TARGETS.items() if folder is None]
    console.show(f"These agents read {SKILLS_DIR.as_posix()} directly: {', '.join(direct)}", read_directly=direct)
    return console.report(problems, f"{len(skills)} skills")


def _sync(args: argparse.Namespace) -> int:
    root = require_repository("reels skills sync", Path.cwd(), setup_is_enough=True)
    agents = detect(Path.home()) if args.detect else [args.agent or "claude-code"]
    if not agents:
        console.warning("found no agent on this computer, name one with --agent")
    elif args.detect:
        console.show(f"found: {', '.join(agents)}", agents=agents)
    for agent in agents:
        result = sync(agent, root)
        for destination in result.copied:
            console.success(f"copied: {destination}")
        for destination in result.removed:
            console.success(f"removed: {destination}")
        if TARGETS[agent] is None:
            console.success(f"{agent} reads .agents/skills directly, nothing to copy")
    return 0


def register(commands: Commands) -> None:
    group = commands.add_parser("skills", help="agent skills").add_subparsers(dest="action", required=True)
    group.add_parser("list", help="show the skills in .agents/skills").set_defaults(handler=_list)
    copy = group.add_parser("sync", help="copy the skills to the folder of an agent")
    which = copy.add_mutually_exclusive_group()
    which.add_argument("--agent", choices=sorted(TARGETS), help="agent to copy for (default: claude-code)")
    which.add_argument("--detect", action="store_true", help="copy for every agent found on this computer")
    copy.set_defaults(handler=_sync)
