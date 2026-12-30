from __future__ import annotations

import argparse
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.film.spec import load_spec
from reelskit.project import mask

UNMASKED = "the recordings, --stems files and texts outside the film and its captions stay as they are"


def _mask(args: argparse.Namespace) -> int:
    data = args.project_dir / "data"
    if not (data / mask.FILE_NAME).is_file():
        raise ValueError(f'no {mask.FILE_NAME} in {data}: write {{"words": ["..."]}} there')
    if (data / "motion.json").is_file() or not (data / "film.json").is_file():
        raise ValueError("mask.json works only with a text film (film.json)")
    spec = load_spec(data / "film.json")
    found = spec.mask
    if found is None or spec.captions is None:
        raise ValueError("the film has no captions, so no word can be masked: add captions with word times")
    for line in mask.listed(found):
        console.show(line)
    notes = mask.notes(found, [block.text for block in spec.blocks.values()])
    for note in notes:
        console.warning(note)
    console.provide(moments=[item._asdict() for item in found.moments], notes=notes)
    console.success(f"{len(found.moments)} masked moments, listen to each one. Not masked: {UNMASKED}")
    return 0


def register(commands: Commands) -> None:
    parser = commands.add_parser("mask", help="list the moments that data/mask.json hides in the captions and sound")
    parser.add_argument("project_dir", type=Path, help="project with data/mask.json")
    parser.set_defaults(handler=_mask)
