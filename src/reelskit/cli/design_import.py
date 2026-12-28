"""The ``import`` command: a design from Figma, or a frame saved as SVG, as an animated film."""

from __future__ import annotations

import argparse
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.integrations import figma
from reelskit.integrations.tokens import load_token
from reelskit.project import design_import, theme
from reelskit.project.scaffold import write_json
from reelskit.project.workspace import THEME
from reelskit.schema import SpecError


def _save_theme(tokens: dict[str, object], root: Path) -> None:
    """Write the styles as the theme, or beside an existing theme which stays."""
    if not tokens:
        console.warning("the file has no color or text styles for the theme")
        return
    target = root / THEME
    if target.exists():
        target = target.with_name("figma-theme.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    write_json(target, tokens)
    try:
        theme.read(target)
    except SpecError as error:
        for problem in error.problems:
            console.warning(problem)
    place = target.relative_to(root).as_posix()
    if target.name == THEME.name:
        console.success(f"styles saved to {place}")
    else:
        console.warning(f"the theme stays. The styles are in {place}, use `reels theme import {place} --replace`")


def _from_link(args: argparse.Namespace, root: Path) -> tuple[design_import.Imported, str]:
    if not args.frame:
        raise ValueError("name the frame with --frame")
    client = figma.Client(figma.file_key(args.source), load_token("figma"))
    data = client.file()
    node = design_import.find_frame(data.get("document", {}), args.frame)
    options = {"svg": {"svg_include_id": "true"}, "png": {}}
    imported = design_import.from_figma(node, root, lambda ids, kind: client.renders(ids, kind, **options[kind]))
    _save_theme(design_import.theme_tokens(data), root)
    return imported, args.source


def _figma(args: argparse.Namespace) -> int:
    root = Path.cwd()
    if args.source.startswith(("http://", "https://")):
        imported, source = _from_link(args, root)
    else:
        path = Path(args.source)
        if path.suffix.lower() != ".svg" or not path.is_file():
            raise FileNotFoundError(f"{args.source} is not a Figma link or an SVG file")
        imported, source = design_import.from_svg(path, root, args.frame or ""), path.name
    written = design_import.save(imported, root, args.project, source, args.replace)
    for warning in imported.warnings:
        console.warning(warning)
    for path in written:
        print(path)
    console.success(
        f"{len(imported.frame.layers)} layers imported. The film page is "
        f"{written[1].resolve().relative_to(root.resolve()).as_posix()}, "
        "name it as `page` in data/motion.json when the project has another one."
    )
    return 0


def register(commands: Commands) -> None:
    group = commands.add_parser("import", help="bring a design into a project")
    actions = group.add_subparsers(dest="action", required=True)
    command = actions.add_parser("figma", help="a Figma frame, by link or from an exported SVG file")
    command.add_argument("source", help="link to the Figma file, or an SVG file of one frame")
    command.add_argument("--frame", help="name of the frame, needed with a link")
    command.add_argument("--project", type=Path, required=True, help="project folder for the film")
    command.add_argument("--replace", action="store_true", help="write over an earlier import of this frame")
    command.set_defaults(handler=_figma)
