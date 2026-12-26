from __future__ import annotations

import argparse
import sys
from pathlib import Path

from reelskit import doctor, doctor_fix
from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.doctor import Finding


def print_findings(findings: list[Finding]) -> None:
    for finding in findings:
        if finding.optional and not finding.ok:
            print(f"[--] {finding.name}: {finding.message}, optional\n       Install: {finding.fix}")
            continue
        print(console.status(finding.ok, f"{finding.name}: {finding.message}"))
        if not finding.ok:
            print(f"       Fix: {finding.fix}")


def _print_filters(has_ffmpeg: bool) -> None:
    """Print what every optional filter allows. Without ffmpeg its own line already says what to install."""
    filters = doctor.check_filters()
    rows = [(item.name, item.state, item.allows) for item in filters]
    print()
    console.show(console.table(("Filter of ffmpeg", "State", "What it allows"), rows), optional_filters=filters)
    print()
    missing = [item.name for item in filters if not item.in_build]
    if missing and has_ffmpeg:
        fix = doctor.FULL_FFMPEG[doctor.current_system()]
        print(f"[--] optional filters: missing {', '.join(missing)}\n       Full build of ffmpeg: {fix}")


def _report(root: Path) -> list[Finding]:
    findings = doctor.examine(root)
    ready = doctor.ready_engines(findings)
    console.provide(checks=findings, ready_engines=ready)
    print_findings(findings)
    _print_filters(all(finding.ok for finding in findings if finding.name == "ffmpeg"))
    print(console.status(bool(ready), f"ready engines: {', '.join(ready) or 'none'}"))
    return findings


def broken_parts(findings: list[Finding]) -> list[str]:
    """Name the parts that ``--fix`` can install now. The browser needs the packages first."""
    broken = [finding.name for finding in findings if not finding.ok and finding.name in doctor_fix.PARTS]
    return [name for name in broken if name != "chromium" or "packages" not in broken]


def _install(part: str, agreed: bool) -> bool:
    """Show the commands of a part one by one and run each of them after a yes."""
    for shown in doctor_fix.commands(part, doctor.current_system()):
        command = doctor_fix.unattended(shown) if agreed else shown
        if program := doctor_fix.missing_installer(command):
            advice = doctor_fix.OTHER_WAYS[program]
            console.warning(f"{part} was not installed, because this computer has no {program}. {advice}")
            return False
        print(f"command for {part}: {doctor_fix.as_text(command)}")
        if not agreed and not console.confirmed("Run it now?", f"{part} was not installed"):
            print(f"[--] {part}: not installed, because you did not agree")
            return False
        sys.stdout.flush()
        doctor_fix.run(command)
    return True


def install_missing(findings: list[Finding], root: Path, agreed: bool) -> bool:
    """Offer every broken part once, and look at the computer again after each installation."""
    offered: set[str] = set()
    installed = False
    while waiting := [part for part in broken_parts(findings) if part not in offered]:
        part = waiting[0]
        offered.add(part)
        if not _install(part, agreed):
            continue
        installed = True
        findings = doctor.examine(root)
        if part in broken_parts(findings):
            console.warning(f"{part} was installed, but does not work yet. Open a new terminal and run `reels doctor`")
        else:
            console.success(f"installed: {part}")
    if not offered:
        console.success("nothing to install: ffmpeg, the packages and Chromium work")
    return installed


def _doctor(args: argparse.Namespace) -> int:
    if args.yes and not args.fix:
        raise ValueError("--yes works only with --fix")
    root = Path.cwd()
    findings = _report(root)
    if args.fix and install_missing(findings, root, args.yes):
        print()
        findings = _report(root)
    elif not args.fix and broken_parts(findings):
        print("Note: `reels doctor --fix` installs a missing part after a question")
    return 0 if doctor.ready_engines(findings) else 1


def register(commands: Commands) -> None:
    command = commands.add_parser("doctor", help="check what this computer needs to render films")
    command.add_argument("--fix", action="store_true", help="offer to install missing parts, one command at a time")
    command.add_argument("--yes", action="store_true", help="run the commands of --fix without a question")
    command.set_defaults(handler=_doctor)
