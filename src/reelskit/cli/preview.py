from __future__ import annotations

import argparse
import contextlib
import tempfile
from functools import partial
from math import ceil
from pathlib import Path

from reelskit.cli import checks, console
from reelskit.cli.arguments import Commands, port
from reelskit.cli.cover import draw
from reelskit.delivery.output import replacing
from reelskit.delivery.settings import Choice, resolve
from reelskit.motion import spec as motion
from reelskit.preview.server import DEFAULT_PORT, open_preview
from reelskit.preview.session import Session


def _save_frame(project: Path, second: float) -> Path:
    """Save one moment as ``reels cover`` does, at the size of the finished film.

    The time in the name is rounded up, as on the page, so ``reels cover --at`` never shows the frame before it.
    """
    picture = project / "out" / f"frame-{ceil(round(second * 100, 3)) / 100:.2f}.png"
    with replacing(picture) as target:
        draw(checks.require_engine_file(project), second, target, resolve(project, Choice()))
    return picture


def _preview(args: argparse.Namespace) -> int:
    path = checks.require_engine_file(args.project)
    if path.name == "motion.json":
        checks.name_access(motion.load_spec(path))
    with tempfile.TemporaryDirectory(prefix="reels-preview-", ignore_cleanup_errors=True) as folder:
        session = Session(args.project, Path.cwd(), Path(folder), partial(_save_frame, args.project))
        with contextlib.closing(session), open_preview(session, args.port) as (address, serve):
            console.success(f"preview of {args.project}: {address} (Ctrl+C to stop)")
            console.provide(address=address)
            with contextlib.suppress(KeyboardInterrupt):
                serve()
    return 0


def register(commands: Commands) -> None:
    preview = commands.add_parser("preview", help="watch a film in the browser while you change it")
    preview.add_argument("project", type=Path)
    preview.add_argument(
        "--port", type=port, help=f"port on this computer (default: {DEFAULT_PORT}, or any free one when it is taken)"
    )
    preview.set_defaults(handler=_preview)
