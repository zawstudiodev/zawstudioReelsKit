from __future__ import annotations

import argparse
from dataclasses import asdict
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.delivery.output import replacing
from reelskit.project import theme
from reelskit.project.design_tokens import FILE_FORM, FONT
from reelskit.project.workspace import THEME
from reelskit.schema import SpecError

ADD_FILE = f"add {FILE_FORM} to it in theme.json"


def _files(source: theme.Theme) -> dict[str, str]:
    return {source.film_name(token): token.file for token in source.tokens if token.file}


def _values(imported: theme.Theme) -> list[dict[str, object]]:
    """Return what ``--json`` tells about each token. A token without a CSS variable has an empty one."""
    return [
        {"name": name, "type": kind, "variable": variable, "value": token.value, "file": token.file}
        for (name, kind, variable, _), token in zip(imported.rows(), imported.tokens, strict=True)
    ]


def _warn_about_files(imported: theme.Theme) -> None:
    """Name the fonts and logos that need a file. An export from a design tool has no paths of this repository."""
    root, files = Path.cwd(), _files(imported)
    for note in imported.missing_files(root):
        console.warning(note)
    for name in (imported.film_name(token) for token in imported.tokens if token.kind == FONT and not token.file):
        console.warning(f"{name} has no font file, so film.json cannot use it: {ADD_FILE}")
    for name, file in _files(theme.load(root)).items() if not theme.problems(root) else ():
        if name not in files:
            console.warning(f"the old theme had the file {file} for {name}, the new one has none: {ADD_FILE}")
    old = None if theme.problems(root) else theme.load(root).watermark
    if old and imported.watermark is None:
        console.warning(f"the old theme had a watermark with the file {old.file}, add it to theme.json again")


def _show_values(shown: theme.Theme) -> None:
    table = console.table(("film.json", "type", "film page", "value"), shown.rows())
    console.show(table, tokens=_values(shown))


def _current() -> Path:
    path = Path.cwd() / THEME
    if not path.is_file():
        raise FileNotFoundError(f"there is no {THEME.as_posix()} yet, run `reels theme import <file>` first")
    return path


def _show(args: argparse.Namespace) -> int:
    path = _current()
    try:
        current = theme.read(path)
    except SpecError as error:
        return console.report(error.problems, "")
    _show_values(current)
    for note in (*current.skipped, *current.shared_variables(), *current.missing_files(Path.cwd())):
        console.warning(note)
    return 0


def _export(args: argparse.Namespace) -> int:
    """Copy the theme as it is, so `theme import` reads it and no value or note of the design tool is lost."""
    source, target = _current(), args.file
    try:
        current = theme.read(source)
    except SpecError as error:
        return console.report(error.problems, "")
    content = source.read_bytes()
    if target.is_file() and target.read_bytes() != content and not args.replace:
        raise FileExistsError(f"{target} holds other content, add --replace to overwrite it")
    target.parent.mkdir(parents=True, exist_ok=True)
    with replacing(target) as temporary:
        temporary.write_bytes(content)
    if any(token.file for token in current.tokens):
        print("Note: the font and logo files are not in the exported theme, copy them with it.")
    console.success(f"theme exported to {target}")
    return 0


def _import(args: argparse.Namespace) -> int:
    source: Path = args.file
    target = Path.cwd() / THEME
    if not source.is_file():
        raise FileNotFoundError(f"no such file: {source}, give the JSON file that your design tool exported")
    try:
        imported = theme.read(source)
    except SpecError as error:
        return console.report(error.problems, "")
    _show_values(imported)
    for note in (*imported.skipped, *imported.shared_variables()):
        console.warning(note)
    if target.is_file() and not args.replace and target.read_bytes() != source.read_bytes():
        raise FileExistsError(f"{THEME.as_posix()} holds another theme, add --replace to overwrite it")
    _warn_about_files(imported)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(source.read_bytes())
    console.success(f"{len(imported.tokens)} values imported to {THEME.as_posix()}")
    return 0


def _check(args: argparse.Namespace) -> int:
    path = Path.cwd() / THEME
    if not path.is_file():
        raise FileNotFoundError(f"no such file: {THEME.as_posix()}, add it or run `reels theme import <file>`")
    try:
        pairs = theme.text_pairs(theme.read(path))
    except SpecError as error:
        return console.report(error.problems, "")
    if not pairs:
        words = ", ".join(sorted(theme.BACKGROUND_WORDS))
        console.warning(f"{THEME.name}: no color pair to check, give a background one of these words: {words}")
        return 0
    rows = [(pair.text, pair.background, f"{pair.contrast:.2f}:1", pair.readable) for pair in pairs]
    table = console.table(("text", "background", "contrast", "readable as"), rows)
    console.show(table, pairs=[asdict(pair) | {"readable": pair.readable} for pair in pairs])
    weak = [pair for pair in pairs if pair.readable != theme.ANY_TEXT]
    for pair in weak:
        advice = "enough only for large text" if pair.readable == theme.LARGE_TEXT else "too weak for any text"
        place = f"{pair.text} on {pair.background}"
        console.warning(f"{THEME.name}: {place} has a contrast of {pair.contrast:.2f}:1, {advice}")
    console.success(f"color pairs checked: {len(pairs)}, weak: {len(weak)}")
    return 0


def register(commands: Commands) -> None:
    group = commands.add_parser("theme", help="brand colors, fonts, sizes and logos in work/assets/brand/theme.json")
    actions = group.add_subparsers(dest="action", required=True)
    load = actions.add_parser("import", help="check a design tokens file and use it as the theme")
    load.add_argument("file", type=Path, help="JSON file in the Design Tokens (DTCG) format")
    load.add_argument("--replace", action="store_true", help="overwrite another theme")
    load.set_defaults(handler=_import)
    show = actions.add_parser("show", help="show the values of the current theme")
    show.set_defaults(handler=_show)
    export = actions.add_parser("export", help="save the current theme to a file that `theme import` reads")
    export.add_argument("file", type=Path, help="file to write, for example brand-theme.json")
    export.add_argument("--replace", action="store_true", help="overwrite a file with other content")
    export.set_defaults(handler=_export)
    check = actions.add_parser("check", help="name the text and background colors that are hard to read together")
    check.set_defaults(handler=_check)
