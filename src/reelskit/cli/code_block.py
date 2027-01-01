"""``reels code``: prepare real code for the ``code()`` block of an animated film."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.delivery.output import replacing
from reelskit.motion import code_tokens
from reelskit.motion.render import packages_fix
from reelskit.standards import MAX_CODE_LINE_CHARS


def prepare(args: argparse.Namespace) -> int:
    """Read the chosen lines and write their colored tokens as JSON. The source files stay unchanged."""
    language = args.language or code_tokens.SUFFIXES.get(args.file.suffix.lower(), "text")
    if language != "text" and code_tokens.highlighter(language) is None:
        console.warning(f"no syntax colors, because the package pygments is missing. Run: {packages_fix('code')}")
    versions = [code_tokens.read_tokens(args.file, code_tokens.parse_lines(args.lines), language)]
    if args.before is not None:
        old = code_tokens.read_tokens(args.before, code_tokens.parse_lines(args.before_lines), language)
        versions.insert(0, old)
    elif args.before_lines is not None:
        raise ValueError("--before-lines works only with --before")
    data = code_tokens.document(versions)
    if data["columns"] > MAX_CODE_LINE_CHARS:
        console.warning(
            f"a line has {data['columns']} characters, above {MAX_CODE_LINE_CHARS} it is too small or too wide "
            "for a phone, so shorten it or choose other lines"
        )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with replacing(args.out) as target:
        target.write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8")
    console.wrote(args.out)
    return 0


def register(commands: Commands) -> None:
    parser = commands.add_parser("code", help="prepare lines of a source file for the code() block of an animated film")
    parser.add_argument("file", type=Path, help="source file")
    parser.add_argument("--out", type=Path, required=True, help="JSON file next to the page of the film")
    parser.add_argument("--lines", help="lines to show, such as 10-24 (default: all)")
    parser.add_argument("--before", type=Path, help="earlier version of the file, to animate the change")
    parser.add_argument("--before-lines", help="lines of the earlier version")
    languages = sorted({*code_tokens.SUFFIXES.values(), "text"})
    parser.add_argument("--language", choices=languages, help="colors to use (default: from the file name)")
    parser.set_defaults(handler=prepare)
