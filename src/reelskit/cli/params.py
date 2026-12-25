"""The options ``--set`` and ``--params``, which give a command the values for the parameters of a film."""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Mapping
from pathlib import Path

from reelskit.cli import console
from reelskit.project import params
from reelskit.project.params import Chosen, Entry, Given, Value
from reelskit.schema import read_object

OPTION = "--set"
_PLAIN = re.compile(r"[\w.-]+")


def _written(text: str) -> tuple[str, str]:
    """Argument type for one value. Only the first equals sign counts, because a value can hold another one."""
    name, sign, value = text.partition("=")
    if not sign or not name.strip():
        raise argparse.ArgumentTypeError(f"must be NAME=VALUE such as price=49, not '{text}'")
    return name.strip(), value


def add_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        OPTION, dest="values", type=_written, action="append", metavar="NAME=VALUE", help="value for a film parameter"
    )
    parser.add_argument("--params", type=Path, metavar="FILE", help="JSON file with values, --set wins over it")
    parser.set_defaults(given=None, chosen=Chosen())


def _read(args: argparse.Namespace) -> Given:
    file: Path | None = args.params
    if file is not None and not file.is_file():
        raise FileNotFoundError(f"the file does not exist: {file}")
    options = {name: Entry(params.place(OPTION, name), value, written=True) for name, value in args.values or ()}
    return (params.from_file(file) if file else {}) | options


def given(args: argparse.Namespace) -> Given:
    """Return the values of both options. The file is read once, so one command never mixes two states of it."""
    if args.given is None:
        args.given = _read(args)
    result: Given = args.given
    return result


def _described(values: Mapping[str, Value]) -> str:
    texts = {name: json.dumps(value, ensure_ascii=False) for name, value in values.items()}
    return ", ".join(f"{name} = {text}" for name, text in texts.items())


def choose(args: argparse.Namespace, path: Path) -> Chosen:
    """Check the values for a film file, show them and keep them. A film without parameters shows nothing."""
    chosen = args.chosen = params.choose(read_object(path), path.name, given(args))
    if chosen.values:
        console.show(f"Values: {_described(chosen.values)}", params=chosen.values)
    return chosen


def _quoted(text: str) -> str:
    return text if _PLAIN.fullmatch(text) else json.dumps(text, ensure_ascii=False)


def options(chosen: Chosen) -> tuple[str, ...]:
    """Return the options that give a film the same values again."""
    texts = {name: params.as_text(value) for name, value in chosen.changed.items()}
    return tuple(f"{OPTION} {name}={_quoted(text)}" for name, text in texts.items())


def named(name: str, chosen: Chosen) -> str:
    """Return the name of a file without its ending. Other values make another film, so they get their own file."""
    return f"{name}.{chosen.name}" if chosen.name else name
