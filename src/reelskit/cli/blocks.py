from __future__ import annotations

import argparse
from pathlib import Path
from textwrap import indent

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.motion.access import PROJECT_FILE
from reelskit.motion.spec import load_spec
from reelskit.project import blocks


def _sample(value: object) -> str:
    return ", ".join(map(str, value)) if isinstance(value, list) else str(value)


def _details(block: blocks.Block) -> dict[str, object]:
    settings = [{"name": setting.name, "about": setting.about, "sample": setting.sample} for setting in block.settings]
    preview = block.preview.as_posix()
    return {
        "name": block.name,
        "about": block.about,
        "length_s": block.length,
        "settings": settings,
        "preview": preview,
    }


def _settings(block: blocks.Block) -> str:
    rows = [(setting.name, setting.about, _sample(setting.sample)) for setting in block.settings]
    title = f"{block.name}, {blocks.seconds(block.length)} s: {block.about}\nPicture: {block.preview}"
    return f"{title}\n\n{indent(console.table(('setting', 'meaning', 'sample'), rows), '  ')}\n"


def _list(args: argparse.Namespace) -> int:
    chosen = blocks.choose(args.names)
    rows = [(block.name, blocks.seconds(block.length), block.about) for block in chosen]
    overview = console.table(("name", "seconds", "what it shows"), rows)
    more = "`reels blocks list <name>` shows the settings and the picture of a scene."
    text = "\n".join(map(_settings, chosen)) if args.names else f"{overview}\n\n{more}"
    console.show(text, blocks=[_details(block) for block in chosen])
    return 0


def _advice(scenes: list[blocks.Scene]) -> str:
    imports = "\n".join(scene.import_line for scene in scenes)
    calls = indent("\n".join(scene.code for scene in scenes), "    ")
    end = blocks.seconds(scenes[-1].end)
    return (
        f"Put this at the top of the film script, in a new project film/film.js:\n\n{imports}\n\n"
        f"Put this in the scenes of createFilm and write your own texts:\n\n{calls}\n\n"
        f"Then the film has {end} s. Set this length as DURATION in the film script, "
        '"duration" in data/motion.json and "duration_s" in data/reel.json.'
    )


def _add(args: argparse.Namespace) -> int:
    chosen = blocks.choose(args.names)
    source = args.project_dir / PROJECT_FILE
    if not source.is_file():
        raise FileNotFoundError(f"no {source.as_posix()}, ready scenes need a project with an animated film")
    spec = load_spec(source)
    folder = blocks.page_folder(args.project_dir, spec)
    added, kept = blocks.copy(chosen, folder)
    target = (folder / blocks.FOLDER).as_posix()
    if kept:
        names = ", ".join(file.name for file in kept)
        console.warning(f"{target} has your own version of {names}, it stays. Delete a file to get the original again")
    for file in added:
        console.wrote(file)
    console.success(f"copied to {target}: {', '.join(file.name for file in added) or 'nothing, it is all there'}")
    scenes = blocks.scenes(chosen, spec.duration)
    code = [
        {
            "name": scene.block.name,
            "import": scene.import_line,
            "scene": scene.code,
            "from": scene.start,
            "to": scene.end,
        }
        for scene in scenes
    ]
    console.show(f"\n{_advice(scenes)}", blocks=code, duration_s=scenes[-1].end)
    return 0


def register(commands: Commands) -> None:
    group = commands.add_parser("blocks", help="ready scenes for animated films")
    actions = group.add_subparsers(dest="action", required=True)
    show = actions.add_parser("list", help="show the ready scenes, or the settings of some of them")
    show.add_argument("names", nargs="*", metavar="name", help="such as quote")
    show.set_defaults(handler=_list)
    add = actions.add_parser("add", help="copy ready scenes into a project")
    add.add_argument("names", nargs="+", metavar="name", help="see `reels blocks list`")
    add.add_argument("project_dir", type=Path)
    add.set_defaults(handler=_add)
