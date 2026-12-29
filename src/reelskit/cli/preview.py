from __future__ import annotations

import argparse
import contextlib
import webbrowser
from pathlib import Path

from reelskit.cli import checks, console
from reelskit.cli.arguments import Commands
from reelskit.preview.server import PreviewServer


def _preview(args: argparse.Namespace) -> int:
    checks.require_engine_file(args.project_dir)
    server = PreviewServer(args.project_dir, args.port)
    server.preview.watch(server.address)
    console.show(f"Preview of {args.project_dir}: {server.address}\nOnly this computer can open it. Ctrl+C ends it.")
    if args.open:
        webbrowser.open(server.address)
    try:
        with contextlib.suppress(KeyboardInterrupt):
            server.serve_forever()
    finally:
        server.server_close()
    return 0


def register(commands: Commands) -> None:
    command = commands.add_parser("preview", help="watch a film in the browser while you change it")
    command.add_argument("project_dir", type=Path)
    command.add_argument("--port", type=int, default=0, help="port on 127.0.0.1 (default: a free one)")
    command.add_argument("--open", action="store_true", help="open the page in the browser")
    command.set_defaults(handler=_preview)
