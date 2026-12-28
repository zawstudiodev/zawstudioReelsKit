from __future__ import annotations

import argparse
import contextlib
import shlex
import shutil
import subprocess
from pathlib import Path

from reelskit import ci, doctor
from reelskit.agents.skills import require_repository
from reelskit.cli import console
from reelskit.cli.arguments import Commands


def _ci(args: argparse.Namespace) -> int:
    root = require_repository("reels ci", Path.cwd())
    with contextlib.chdir(root):
        results = ci.run(root, include_tests=not args.skip_tests)
    console.provide(checks=results)
    for result in results:
        console.row(result.ok, result.name, result.message)
    failed = [result.name for result in results if not result.ok]
    print(console.status(not failed, f"CI: failed checks: {', '.join(failed)}" if failed else "CI: all checks passed"))
    return 1 if failed else 0


def _show(finding: doctor.Finding) -> None:
    if not finding.optional:
        print(console.status(finding.ok, f"{finding.name}: {finding.message}"))
        if not finding.ok:
            print(f"       Fix: {finding.fix}")
    elif finding.ok:
        print(console.status(True, f"{finding.name}: ready, {finding.message}"))
    else:
        state = "" if finding.message.startswith("missing") else "missing, "
        print(f"[--] {finding.name}: {state}{finding.message}, optional")
        if finding.allows:
            print(f"       Would allow: {finding.allows}")
        print(f"       Install: {finding.fix}")


def _run(step: doctor.Install) -> bool:
    """Show the commands of one part, ask, and run them. A failure stops this part only."""
    if shutil.which(step.commands[0][0]) is None:
        console.warning(f"{step.part}: cannot install it, because {step.commands[0][0]} is not on this computer")
        return False
    console.show(f"To install {step.part}, these commands would run:")
    for command in step.commands:
        console.show(f"    {shlex.join(command)}")
    if not console.confirmed(f"Run them and install {step.part}?", "nothing was installed"):
        console.show(f"skipped {step.part}, nothing was installed")
        return False
    for command in step.commands:
        program = shutil.which(command[0]) or command[0]
        code = subprocess.run([program, *command[1:]], check=False).returncode
        if code:
            console.failure(
                f"{step.part}: `{shlex.join(command)}` ended with code {code}. "
                "Nothing else was run, read its output above"
            )
            return False
    console.success(f"{step.part}: installed")
    return True


def _fix(findings: list[doctor.Finding], root: Path) -> list[doctor.Finding]:
    steps = doctor.installs(findings, doctor.system_name())
    if not steps:
        console.show("Nothing here can be installed by the kit, follow the advice above.")
        return findings
    installed = [_run(step) for step in steps]
    if not any(installed):
        return findings
    console.show("Open a new terminal if a new program is not found. Checking again:")
    findings = doctor.examine(root)
    for finding in findings:
        _show(finding)
    return findings


def _doctor(args: argparse.Namespace) -> int:
    findings = doctor.examine(Path.cwd())
    for finding in findings:
        _show(finding)
    if args.fix:
        findings = _fix(findings, Path.cwd())
    ready = doctor.ready_engines(findings)
    console.provide(checks=findings, ready_engines=ready)
    print(console.status(bool(ready), f"ready engines: {', '.join(ready) or 'none'}"))
    return 0 if ready else 1


def register(commands: Commands) -> None:
    examine = commands.add_parser("doctor", help="check what this computer needs to render films")
    examine.add_argument(
        "--fix", action="store_true", help="offer to install missing parts, each command is shown and needs a yes"
    )
    examine.set_defaults(handler=_doctor)

    command = commands.add_parser("ci", help="run the CI checks locally (the same as in GitHub Actions)")
    command.add_argument("--skip-tests", action="store_true", help="skip the unit tests")
    command.set_defaults(handler=_ci)
