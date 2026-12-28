"""``reels prompter``: show the script on this computer, or on a phone, while you record."""

from __future__ import annotations

import argparse
import contextlib
import secrets
import sys
import webbrowser
from dataclasses import asdict
from pathlib import Path

from reelskit.cli import console, json_output, params
from reelskit.cli.arguments import Commands
from reelskit.delivery import prompter
from reelskit.project.prompter import read_script
from reelskit.project.results import project_name
from reelskit.shell import quoted


def _port(text: str) -> int:
    if not text.isdigit() or int(text) > 65535:
        raise argparse.ArgumentTypeError(f"must be a port from 0 to 65535, not '{text}'")
    return int(text)


def _prompter(args: argparse.Namespace) -> int:
    project: Path = args.project_dir
    if not project.is_dir():
        raise FileNotFoundError(f"the project folder does not exist: {project}")
    script = read_script(project, params.given(args))
    if script.note:
        console.warning(script.note)
    page = prompter.build(project_name(project), asdict(script) | {"mirrored": args.mirror})
    path = f"/{secrets.token_urlsafe(9)}/" if args.phone else "/"
    host = prompter.network_address() if args.phone else prompter.LOCAL
    listen = prompter.EVERY_ADDRESS if args.phone else prompter.LOCAL
    with prompter.PageServer((listen, args.port), page, path, local_only=not args.phone) as server:
        url = f"http://{host}:{server.server_port}{path}"
        count = f"{len(script.parts)} {script.kind}{'' if len(script.parts) == 1 else 's'}"
        console.success(f"teleprompter: {count} in {script.duration:g} s from {script.source}")
        console.provide(url=url, duration_s=script.duration)
        console.show(f"Open {url}")
        if args.phone:
            console.warning("everyone in your network who has this address can read the script until you stop")
        else:
            console.show(f"To read it on a phone, run `reels prompter {quoted(project)} --phone`.")
        console.show("Space starts and pauses. Press Ctrl+C here to stop.")
        sys.stdout.flush()
        if not args.phone and not args.no_open and json_output.active() is None:
            webbrowser.open(url)
        with contextlib.suppress(KeyboardInterrupt):
            server.serve_forever()
    return 0


def register(commands: Commands) -> None:
    command = commands.add_parser("prompter", help="show the script as a teleprompter while you record")
    command.add_argument("project_dir", type=Path)
    params.add_options(command)
    command.add_argument("--mirror", action="store_true", help="start mirrored, for the glass of a teleprompter")
    command.add_argument("--phone", action="store_true", help="open the page to your network, to read it on a phone")
    command.add_argument("--port", type=_port, default=0, help="port of the page (default: a free one)")
    command.add_argument("--no-open", action="store_true", help="do not open the page in the browser")
    command.set_defaults(handler=_prompter)
