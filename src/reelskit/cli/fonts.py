from __future__ import annotations

import argparse
from pathlib import Path

from reelskit.cli import checks, console
from reelskit.cli.arguments import Commands
from reelskit.film import spec as film
from reelskit.film.font import list_characters, load_font
from reelskit.film.font_details import REGULAR, FontDetails
from reelskit.motion import spec as motion
from reelskit.motion.page_fonts import Findings
from reelskit.project import alphabets, font_check, open_fonts
from reelskit.project.assets import MANIFEST_NAME
from reelskit.project.workspace import ASSETS


def _say_weights(details: FontDetails, path: str) -> None:
    """Tell which weight ffmpeg draws, because it cannot choose one from a font that holds many."""
    if not details.is_variable:
        return
    low, high = details.weights
    message = f"weights of {path}: {low} to {high} for a film page, film.json draws {details.weight}"
    if details.weight == REGULAR:
        console.success(message)
    else:
        console.warning(f"{message} and not {REGULAR}, so look at a frame first")


def _say_letters(font: Path) -> None:
    """Say what the font can write. Polish has a line of its own, because many fonts miss only its letters."""
    missing = alphabets.missing_letters(load_font(font))
    if polish := missing[alphabets.POLISH]:
        console.warning(f"Polish letters: {font.name} has no {list_characters(polish)}")
    else:
        console.success(f"Polish letters: {font.name} has all of them")
    whole = [language for language, letters in missing.items() if not letters]
    others = [language for language, letters in missing.items() if letters]
    console.show(f"All letters: {', '.join(whole) or 'none of the languages that the kit knows'}", languages=whole)
    if others:
        console.show(f"Letters are missing: {', '.join(others)}", incomplete_languages=others)


def _add(args: argparse.Namespace) -> int:
    family = open_fonts.find(args.name)
    saved = open_fonts.add(family, Path.cwd() / ASSETS, italic=args.italic, overwrite=args.replace)
    author = f" by {family.author}" if family.author else ""
    version = f", version {saved[0].details.version}" if saved[0].details.version else ""
    paths = [(ASSETS / item.record.path).as_posix() for item in saved]
    for path in paths:
        console.success(f"font saved: {path}")
    console.success(f"license saved: {(ASSETS / str(saved[0].record.extra['license_file'])).as_posix()}")
    console.wrote(ASSETS / MANIFEST_NAME)
    console.success(f"font source: {family.name}{author}{version}, {family.license.name}, from {family.page}")
    for item, path in zip(saved, paths, strict=True):
        _say_weights(item.details, path)
    _say_letters(Path(paths[0]))
    console.provide(family=family.name, fonts=[item.record.to_dict() for item in saved])
    return 0


def _look(path: Path) -> Findings:
    if path.name == "film.json":
        return font_check.check_text_film(film.load_spec(path), Path.cwd())
    spec = motion.load_spec(path)
    checks.require_renderable(spec)
    return font_check.check_animated_film(spec, Path.cwd())


def _check(args: argparse.Namespace) -> int:
    found = _look(checks.require_engine_file(args.project_dir))
    for note in found.notes:
        console.warning(note)
    console.provide(problems=found.problems)
    return console.report(found.problems, "no character is missing in the fonts that were checked")


def register(commands: Commands) -> None:
    group = commands.add_parser("fonts", help="download an open font with its license, check the letters of a film")
    actions = group.add_subparsers(dest="action", required=True)
    add = actions.add_parser("add", help="download an open font to work/assets/fonts")
    add.add_argument("name", help='name of the family on fonts.google.com, such as "Inter"')
    add.add_argument("--italic", action="store_true", help="also download the italic files")
    add.add_argument("--replace", action="store_true", help="overwrite older files of the same family")
    add.set_defaults(handler=_add)
    check = actions.add_parser("check", help="look for characters that the fonts of a film do not have")
    check.add_argument("project_dir", type=Path)
    check.set_defaults(handler=_check)
