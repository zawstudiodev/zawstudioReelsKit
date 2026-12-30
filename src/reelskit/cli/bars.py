from __future__ import annotations

import argparse
import json
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.film.bars import inside_bars
from reelskit.film.clips import read_source


def _bars(args: argparse.Namespace) -> int:
    clip: Path = args.clip
    if not clip.is_file():
        raise ValueError(f"missing clip file: {clip}")
    width, height = read_source(clip.resolve()).upright_size
    area = inside_bars(clip.resolve(), (width, height))
    console.provide(crop=list(area) if area else None)
    if area is None:
        console.success(f"{clip.name} has no black bars")
        return 0
    console.show(f"{clip.name}: the picture inside the black bars is {area[2]}x{area[3]} of {width}x{height}")
    console.show(f'Add this to its clip in film.json: "crop": {json.dumps(area)}')
    return 0


def register(commands: Commands) -> None:
    parser = commands.add_parser("bars", help="find black bars inside the picture of a clip")
    parser.add_argument("clip", type=Path, help="video to look at")
    parser.set_defaults(handler=_bars)
