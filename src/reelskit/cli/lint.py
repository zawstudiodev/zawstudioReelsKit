from __future__ import annotations

import argparse
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.project.page_lint import page_findings


def _lint(args: argparse.Namespace) -> int:
    found = page_findings(args.project_dir)
    if found is None:
        raise FileNotFoundError(f"no animated film to read: {args.project_dir / 'data' / 'motion.json'} has no page")
    return console.report(found, "the film page has no unsafe code")


def register(commands: Commands) -> None:
    lint = commands.add_parser("lint", help="find code in an animated film that can give another picture in a render")
    lint.add_argument("project_dir", type=Path)
    lint.set_defaults(handler=_lint)
