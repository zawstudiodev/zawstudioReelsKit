from __future__ import annotations

import argparse
from dataclasses import asdict
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.project import blocks


def _list(args: argparse.Namespace) -> int:
    found = blocks.catalogue()
    values = [asdict(block) | {"preview": block.preview.as_posix()} for block in found]
    lines = []
    for block in found:
        lines.append(f"{block.name}: {block.description} ({block.function})")
        lines.extend(f"  {name}: {meaning}" for name, meaning in block.settings.items())
        lines.append(f"  preview: {block.preview.as_posix()}")
    console.show("\n".join(lines), blocks=values)
    return 0


def _add(args: argparse.Namespace) -> int:
    block = blocks.find(args.name)
    for path in blocks.add(block, args.project, args.replace):
        console.wrote(path)
    console.success(f"block {block.name} is in the project")
    print(f"In film/film.js: import {{ {block.function} }} from './blocks/{block.name}.js';")
    print(f"and in createFilm: scenes: [{block.function}(stage, {{ at: 0 }})]")
    return 0


def register(commands: Commands) -> None:
    parser = commands.add_parser("blocks", help="ready blocks of animated films: list them or copy one into a project")
    actions = parser.add_subparsers(dest="action", required=True)
    listing = actions.add_parser("list", help="name the blocks with their settings and preview pictures")
    listing.set_defaults(handler=_list)
    adding = actions.add_parser("add", help="copy the source of a block into film/blocks of a project")
    adding.add_argument("name", help="name of the block, see `reels blocks list`")
    adding.add_argument("project", type=Path, help="folder of the project")
    adding.add_argument("--replace", action="store_true", help="overwrite a copy that was changed")
    adding.set_defaults(handler=_add)
