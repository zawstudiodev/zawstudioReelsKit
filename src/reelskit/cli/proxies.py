from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.cli.columns import size_text
from reelskit.film.proxy import CACHE


def _proxies(args: argparse.Namespace) -> int:
    folder = Path.cwd() / CACHE
    files = list(folder.glob("*.mp4"))
    total = size_text(sum(file.stat().st_size for file in files))
    console.provide(files=len(files), cleared=args.clear)
    if not args.clear:
        console.show(f"{len(files)} light copies, {total}, in {CACHE.as_posix()}")
        return 0
    if folder.is_dir():
        shutil.rmtree(folder)
    console.success(f"removed {len(files)} light copies, {total}")
    return 0


def register(commands: Commands) -> None:
    parser = commands.add_parser("proxies", help="show or remove the light copies of large clips")
    parser.add_argument("--clear", action="store_true", help="remove them, previews make them again")
    parser.set_defaults(handler=_proxies)
