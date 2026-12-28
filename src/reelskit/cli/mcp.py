"""``reels mcp``: the MCP server for agents without a terminal."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from reelskit.cli.arguments import Commands
from reelskit.integrations import mcp


def start(args: argparse.Namespace) -> int:
    if args.folder is not None:
        os.chdir(args.folder)
    mcp.serve(sys.stdin.buffer, sys.stdout.buffer)
    return 0


def register(commands: Commands) -> None:
    parser = commands.add_parser("mcp", help="serve reading and checking tools to an agent over stdin and stdout (MCP)")
    parser.add_argument("--folder", type=Path, help="folder that holds work/ (default: the current folder)")
    parser.set_defaults(handler=start)
