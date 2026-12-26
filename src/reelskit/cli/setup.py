from __future__ import annotations

import argparse
from pathlib import Path

from reelskit import doctor
from reelskit.agents.sync import TARGETS
from reelskit.cli import console
from reelskit.cli.agents import copy_skills
from reelskit.cli.arguments import Commands
from reelskit.cli.doctor import broken_parts, install_missing, print_findings
from reelskit.doctor import Finding
from reelskit.project import workspace
from reelskit.project.setup import projects, set_up


def _create(folder: Path) -> str:
    """Create the folder and return the path of the project to render first."""
    created = set_up(folder)
    console.success(f"work folder: {folder / workspace.WORK}")
    if created:
        console.success(f"project created: {created if folder == Path.cwd() else folder / created}")
        return created.as_posix()
    names = projects(folder)
    console.success(f"projects that were already there: {len(names)}")
    return (workspace.PROJECTS / names[0]).as_posix()


def _offer(findings: list[Finding], folder: Path, agreed: bool) -> list[Finding]:
    """Offer the missing parts and look at the computer again. The folder is of use also when nobody answers."""
    try:
        installed = install_missing(findings, folder, agreed)
    except console.NoAnswer:
        console.warning("nobody answered, so the missing parts were not installed. `reels doctor --fix` offers them")
        return findings
    return doctor.examine(folder) if installed else findings


def _check_computer(folder: Path, agreed: bool) -> list[str]:
    """Return the engines that work after the offer to install what is missing."""
    findings = doctor.examine(folder)
    print_findings(findings)
    if broken_parts(findings):
        findings = _offer(findings, folder, agreed)
    ready = doctor.ready_engines(findings)
    console.provide(checks=findings, ready_engines=ready)
    print(console.status(bool(ready), f"ready engines: {', '.join(ready) or 'none'}"))
    return ready


def _next_steps(folder: Path, project: str, ready: bool) -> str:
    steps = [f"run `reels render {project}`", "change the film in its folder, or start one with `reels init <name>`"]
    if not ready:
        steps.insert(0, "run `reels doctor --fix`, because the sample animation needs the missing parts")
    if folder != Path.cwd():
        steps.insert(0, f"open a terminal in {folder}, because reels finds these films only from there")
    return "\n".join(f"  {number}. {step}" for number, step in enumerate(steps, 1))


def _setup(args: argparse.Namespace) -> int:
    folder: Path = args.folder.resolve()
    project = _create(folder)
    if args.agent:
        copy_skills(args.agent, folder)
    ready = _check_computer(folder, args.yes)
    console.provide(folder=str(folder), project=project)
    print(f"Next steps:\n{_next_steps(folder, project, 'motion' in ready)}")
    return 0


def register(commands: Commands) -> None:
    command = commands.add_parser("setup", help="prepare a folder for films, with a first project")
    command.add_argument("folder", type=Path, nargs="?", default=Path(), help="any folder (default: the current one)")
    command.add_argument("--agent", choices=sorted(TARGETS), help="also copy the skills for this agent")
    command.add_argument("--yes", action="store_true", help="install missing parts without a question")
    command.set_defaults(handler=_setup)
