"""The ``--notify`` option: a desktop notification when a long command ends."""

from __future__ import annotations

import argparse
from collections.abc import Callable

from reelskit.cli import console
from reelskit.integrations import notification

TITLE = "ZAWStudio Reels Kit"

Handler = Callable[[argparse.Namespace], int]


def add_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--notify", action="store_true", help="show a desktop notification when the command ends")


def notified(handler: Handler) -> Handler:
    """Return the handler of a command that tells how it ended, when ``--notify`` asks for it.

    A command that the user stops says nothing, because the user is at the terminal. A dry run says nothing either,
    because it does nothing and ends at once.
    """

    def run(args: argparse.Namespace) -> int:
        if not args.notify or getattr(args, "dry_run", False):
            return handler(args)
        try:
            code = handler(args)
        except Exception:
            _tell(args, "failed")
            raise
        _tell(args, "finished with problems" if code else "finished")
        return code

    return run


def _tell(args: argparse.Namespace, result: str) -> None:
    """Show the notification. A computer that cannot show it gets a warning, and the result stays the same."""
    try:
        notification.show(TITLE, f"reels {args.command} {args.project_dir.resolve().name}: {result}")
    except OSError as error:
        console.warning(f"the desktop notification was not shown: {error}")
