from __future__ import annotations

import argparse
from dataclasses import asdict

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.project import templates


def _list(args: argparse.Namespace) -> int:
    found = templates.built_in()
    rows = [(template.name, template.description) for template in found]
    console.show(console.table(("template", "what it is for"), rows), templates=[asdict(item) for item in found])
    print("Start one with `reels init my-film --template <name>`. A folder of your own works too.")
    return 0


def register(commands: Commands) -> None:
    commands.add_parser("templates", help="list the templates of `reels init --template`").set_defaults(handler=_list)
