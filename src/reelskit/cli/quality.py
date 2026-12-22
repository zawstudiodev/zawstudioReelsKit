from __future__ import annotations

import argparse
from pathlib import Path

from reelskit import ci
from reelskit.cli import console
from reelskit.cli.arguments import Commands


def _ci(args: argparse.Namespace) -> int:
    results = ci.run(Path.cwd(), include_tests=not args.skip_tests)
    for result in results:
        print(console.status(result.ok, f"{result.name}: {result.message}"))
    failed = [result.name for result in results if not result.ok]
    print(console.status(not failed, f"CI: failed checks: {', '.join(failed)}" if failed else "CI: all checks passed"))
    return 1 if failed else 0


def register(commands: Commands) -> None:
    command = commands.add_parser("ci", help="run the CI checks locally (the same as in GitHub Actions)")
    command.add_argument("--skip-tests", action="store_true", help="skip the unit tests")
    command.set_defaults(handler=_ci)
