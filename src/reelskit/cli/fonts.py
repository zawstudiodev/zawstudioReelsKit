from __future__ import annotations

import argparse
from pathlib import Path

from reelskit.cli import checks, console, history
from reelskit.cli.arguments import Commands
from reelskit.project import assets, font_check, fonts, workspace


def _add(args: argparse.Namespace) -> int:
    root = Path.cwd() / workspace.ASSETS
    added = fonts.add(root, args.name)
    for record in added.records:
        console.wrote(workspace.ASSETS / record.path)
    console.wrote(workspace.ASSETS / assets.MANIFEST_NAME)
    console.provide(entries=[record.to_dict() for record in added.records], languages=added.languages)
    console.success(f"added {added.folder.relative_to(Path.cwd()).as_posix()}, {added.records[-1].license}")
    if added.polish_missing:
        console.warning(f"Polish letters: missing {' '.join(added.polish_missing)}")
    else:
        console.success("Polish letters: all present")
    console.show(f"Languages covered: {', '.join(added.languages) or 'none of the checked ones'}")
    history.record("assets_added", count=len(added.records))
    return 0


def _check(args: argparse.Namespace) -> int:
    project: Path = args.project
    root = Path.cwd()
    engine = checks.require_engine_file(project)
    files = [args.font.as_posix()] if args.font else font_check.film_fonts(project, engine, root)
    if not files:
        raise ValueError("the files of the film do not name a .ttf or .otf file, add --font PATH")
    console.provide(fonts=files)
    return console.report(
        font_check.problems(project, root, files), f"every character of the texts is in {' and '.join(files)}"
    )


def register(commands: Commands) -> None:
    group = commands.add_parser("fonts", help="open fonts with their license")
    actions = group.add_subparsers(dest="action", required=True)
    add = actions.add_parser("add", help="download a family from Google Fonts into work/assets/fonts")
    add.add_argument("name", help='name of the family, for example "Inter"')
    add.set_defaults(handler=_add)
    check = actions.add_parser("check", help="find characters of a film that its font cannot draw")
    check.add_argument("project", type=Path, help="project folder")
    check.add_argument("--font", type=Path, metavar="FILE", help="font to check (default: the fonts of the film)")
    check.set_defaults(handler=_check)
