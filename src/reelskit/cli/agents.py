from __future__ import annotations

import argparse
import dataclasses
from collections import Counter
from pathlib import Path

from reelskit.agents.skills import discover, require_repository
from reelskit.agents.sync import places, sync
from reelskit.agents.targets import TARGETS, installed
from reelskit.cli import console
from reelskit.cli.arguments import Commands


def _cell(folders: dict[str, bool]) -> str:
    return ", ".join(folder if current else f"{folder} (differs)" for folder, current in folders.items())


def _warn_about_old_copies(found: list[dict[str, bool]]) -> None:
    old = Counter(folder for folders in found for folder, current in folders.items() if not current)
    agents = {target.reads.as_posix(): name for name, target in TARGETS.items()}
    for folder, count in old.items():
        console.warning(
            f"copies in {folder} that differ from .agents/skills: {count}. "
            f"Run reels skills sync --agent {agents[folder]}"
        )


def _list(_: argparse.Namespace) -> int:
    root = require_repository("reels skills list", Path.cwd())
    skills, problems = discover(root)
    found = [places(skill, root) for skill in skills]
    rows = [(skill.name, _cell(folders), skill.description[:70]) for skill, folders in zip(skills, found, strict=True)]
    objects = [
        dataclasses.asdict(skill)
        | {"installed": [{"folder": folder, "up_to_date": current} for folder, current in folders.items()]}
        for skill, folders in zip(skills, found, strict=True)
    ]
    console.show(console.table(("Skill", "Installed in", "Description"), rows), skills=objects)
    _warn_about_old_copies(found)
    return console.report(problems, f"{len(skills)} skills")


def _copy(agent: str, root: Path) -> None:
    result = sync(agent, root)
    for destination in result.copied:
        console.success(f"copied: {destination}")
    for destination in result.removed:
        console.success(f"removed: {destination}")
    if TARGETS[agent].folder is None:
        console.success(f"{agent} reads .agents/skills directly, nothing to copy")


def _sync(args: argparse.Namespace) -> int:
    root = require_repository("reels skills sync", Path.cwd())
    if not args.detect:
        _copy(args.agent, root)
        return 0
    found = installed(Path.home())
    console.provide(detected=[{"agent": agent, "sign": sign} for agent, sign in found.items()])
    for agent, sign in found.items():
        console.success(f"found {agent}: {sign}")
        _copy(agent, root)
    if not found:
        console.warning("no known agent tool was found on this computer. Name one with --agent")
    return 0


def register(commands: Commands) -> None:
    group = commands.add_parser("skills", help="agent skills").add_subparsers(dest="action", required=True)
    group.add_parser("list", help="show the skills and the folders that hold them").set_defaults(handler=_list)
    copy = group.add_parser("sync", help="copy the skills to the folder of an agent that does not read .agents/skills")
    choice = copy.add_mutually_exclusive_group()
    choice.add_argument("--agent", default="claude-code", choices=sorted(TARGETS))
    choice.add_argument("--detect", action="store_true", help="find the agent tools of this computer and sync each")
    copy.set_defaults(handler=_sync)
