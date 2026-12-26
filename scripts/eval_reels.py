"""Run `reels` for an agent in a skill test and write the command down. The first argument is the file for the list."""

from __future__ import annotations

import sys
from pathlib import Path

from reelskit.cli.app import main as reels


def main(arguments: list[str]) -> int:
    log, *command = arguments
    with Path(log).open("a", encoding="utf-8") as file:
        file.write(" ".join(command).replace("\n", " ").replace("\\", "/") + "\n")
    return reels(command)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
