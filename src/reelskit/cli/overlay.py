from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from reelskit.cli import console
from reelskit.delivery.file_type import require_type
from reelskit.motion.overlay import OVERLAYS, Overlay

DEFAULT_FORMAT = "mov"


def choose(args: argparse.Namespace, path: Path) -> Overlay | None:
    """Return the format that keeps the transparency, or None for a usual film."""
    if not args.transparent:
        if args.format is not None:
            raise ValueError("--format works only with --transparent, because a film is always an MP4 file")
        return None
    if path.name != "motion.json":
        raise ValueError(f"--transparent works only with motion.json, and {path} always has a background")
    if args.keep:
        raise ValueError("--keep saves only the whole film, remove --transparent")
    return OVERLAYS[args.format or DEFAULT_FORMAT]


def require_name(out: Path, overlay: Overlay | None) -> None:
    """Refuse a file name that does not fit the format. A folder of pictures can have any name."""
    if overlay is None:
        require_type(out, ".mp4")
    elif overlay.sound:
        require_type(out, overlay.ending)


def warn_about_solid(moments: Sequence[float]) -> None:
    if moments:
        seconds = ", ".join(f"{moment:.1f}" for moment in moments)
        console.warning(f"the overlay covers the whole picture at {seconds} s, check that it is meant so")


def add_options(render: argparse.ArgumentParser) -> None:
    render.add_argument(
        "--transparent", action="store_true", help="save motion.json without a background, to place it on another film"
    )
    formats = ", ".join(f"{overlay.name} is {overlay.label}" for overlay in OVERLAYS.values())
    render.add_argument(
        "--format", choices=tuple(OVERLAYS), help=f"file of --transparent: {formats} (default: {DEFAULT_FORMAT})"
    )
