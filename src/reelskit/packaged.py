"""The installed package: its name, its version of the documentation and the command that adds an extra to it."""

from __future__ import annotations

import sys
from pathlib import Path

from reelskit import __version__

NAME = "reelskit"
FILES = f"https://github.com/zawstudiodev/zawstudioReelsKit/blob/v{__version__}"
RECEIPTS = {"uv": "uv-receipt.toml", "pipx": "pipx_metadata.json", "bundle": "reels-bundle.txt"}
UV_CACHE = "archive-v"


def manager() -> str:
    """Return what keeps the kit as a tool: ``uv``, ``pipx``, ``uvx`` for one run, ``bundle``, or an empty text.

    ``bundle`` is the folder with its own Python that winget, Scoop and Homebrew install.
    Only the commands of the kit itself are in PATH then, not the ones of its packages such as playwright.
    """
    prefix = Path(sys.prefix)
    for name, receipt in RECEIPTS.items():
        if (prefix / receipt).is_file():
            return name
    return "uvx" if prefix.resolve().parent.name.startswith(UV_CACHE) else ""


def add_extra(extra: str) -> str:
    """Return the command that adds an extra to the installed kit.

    A tool is installed again instead of getting an addition, so the extra of the animations stays in.
    """
    tool = f"{NAME}[{','.join(dict.fromkeys(('motion', extra)))}]"
    match manager():
        case "uv" | "uvx":
            return f'uv tool install "{tool}"'
        case "pipx":
            return f'pipx install --force "{tool}"'
        case "bundle":
            return f'"{sys.executable}" -m pip install "{NAME}[{extra}]"'
    return f'python -m pip install "{NAME}[{extra}]"'
