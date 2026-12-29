"""The ``share-local`` command: watch the newest film on a phone in the same network."""

from __future__ import annotations

import argparse
import os
import secrets
import sys
from pathlib import Path

from reelskit.cli import console, json_output, quiet
from reelskit.cli.arguments import Commands
from reelskit.delivery import qr, share
from reelskit.project.results import results_folder
from reelskit.standards import SHARE_MAX_MINUTES, SHARE_MINUTES

WARNING = (
    "until the server stops, everybody in your network who has the address can watch the film, and the connection is "
    "not encrypted. Use it only in a network that you trust"
)


def _ansi_colors() -> bool:
    """Tell whether the terminal shows colors, and switch them on in an old Windows console."""
    if not sys.stdout.isatty() or "NO_COLOR" in os.environ:
        return False
    if sys.platform == "win32":
        import ctypes

        kernel = ctypes.windll.kernel32
        handle, mode = kernel.GetStdHandle(-11), ctypes.c_uint32()
        return bool(kernel.GetConsoleMode(handle, ctypes.byref(mode)) and kernel.SetConsoleMode(handle, mode.value | 4))
    return True


def _picture(address: str) -> str:
    grid = qr.matrix(address)
    if not _ansi_colors():
        return qr.text_picture(grid, dark_on_light=False)
    lines = qr.text_picture(grid, dark_on_light=True).split("\n")
    return "\n".join(f"\x1b[30;107m{line}\x1b[0m" for line in lines)


def _minutes(value: str) -> float:
    try:
        minutes = float(value)
    except ValueError:
        minutes = 0
    if not 0 < minutes <= SHARE_MAX_MINUTES:
        raise argparse.ArgumentTypeError(f"must be a number of minutes up to {SHARE_MAX_MINUTES:g}, not '{value}'")
    return minutes


def _port(value: str) -> int:
    try:
        port = int(value)
    except ValueError:
        port = -1
    if not 0 <= port <= 65535:
        raise argparse.ArgumentTypeError(f"must be a port from 0 to 65535, not '{value}'")
    return port


def _share(args: argparse.Namespace) -> int:
    if not args.lan:
        raise ValueError("this opens your computer to the network, so add --lan to say that you want it")
    if json_output.active() is not None or quiet.active():
        raise ValueError("share-local shows a code to scan, so it cannot run with --json or --quiet")
    project: Path = args.project_dir
    film = share.newest_film(results_folder(project))
    host = share.lan_host(args.address)
    route = f"/{secrets.token_urlsafe(12)}{film.suffix.lower()}"

    def played(client: str) -> None:
        console.show(f"a device at {client} is loading the film")

    with share.FilmServer((host, args.port), film, route, played) as server:
        url = f"http://{host}:{server.server_address[1]}{route}"
        console.warning(WARNING)
        console.show(_picture(url))
        console.show(f"film: {film}")
        console.show(f"address: {url}")
        console.show(f"the server stops in {args.minutes:g} minutes, or now with Ctrl+C")
        console.show("if the phone cannot connect, allow Python in the firewall for private networks only")
        sys.stdout.flush()
        try:
            share.serve(server, args.minutes * 60)
        except KeyboardInterrupt:
            console.show("")
    console.success("the server stopped")
    return 0


def register(commands: Commands) -> None:
    local = commands.add_parser("share-local", help="watch the newest film on a phone in the same network")
    local.add_argument("project_dir", type=Path)
    local.add_argument("--lan", action="store_true", help="needed: serve the film to your home network")
    local.add_argument("--minutes", type=_minutes, default=SHARE_MINUTES, help="stop after this time (default: 15)")
    local.add_argument("--address", help="address of this computer in the home network, when there are several")
    local.add_argument("--port", type=_port, default=0, help="port (default: a free one)")
    local.set_defaults(handler=_share)
