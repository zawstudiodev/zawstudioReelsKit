from __future__ import annotations

import argparse
import os
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.delivery.file_type import require_type
from reelskit.delivery.loop import check, save_preview
from reelskit.delivery.settings import read_json


def _find_film(path: Path) -> Path:
    """Accept a film, or a project folder with a rendered film."""
    if not path.is_dir():
        return path
    film = path / "out" / f"{os.path.basename(os.path.abspath(path))}.mp4"
    if not film.is_file():
        raise FileNotFoundError(f"{film} does not exist, run `reels render {path}` first or name another film")
    return film


def _preview_file(film: Path) -> Path:
    return film.with_name(f"{film.stem}.loop.mp4")


def _report(film: Path, preview: Path) -> None:
    loop = check(film)
    show = console.success if loop.smooth else console.warning
    show(f"loop of {film.name}, {loop}")
    console.success(f"saved the end and the start of the film as a preview: {save_preview(loop, preview)}")


def check_after_render(project: Path, film: Path) -> None:
    """Check a new film when its project asks for it. The film is ready, so a failed check gives only a warning."""
    if not read_json(project / "data" / "reel.json").get("loop", False):
        return
    try:
        _report(film, _preview_file(film))
    except (OSError, RuntimeError, ValueError) as error:
        console.warning(f"the loop check stopped: {error}")


def _loop(args: argparse.Namespace) -> int:
    film = _find_film(args.film)
    preview: Path = args.out or _preview_file(film)
    require_type(preview, ".mp4")
    _report(film, preview)
    return 0


def register(commands: Commands) -> None:
    loop = commands.add_parser("loop", help="check if a film loops smoothly and save a preview of the join")
    loop.add_argument("film", type=Path, help="video file, or a project folder with a rendered film")
    loop.add_argument("--out", type=Path, help="MP4 file for the preview (default: <film>.loop.mp4 next to the film)")
    loop.set_defaults(handler=_loop)
