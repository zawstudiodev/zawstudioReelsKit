from __future__ import annotations

import argparse
import sys
from functools import partial

from reelskit import __version__, defaults
from reelskit import plugins as installed_plugins
from reelskit.cli import (
    agents,
    assets,
    audio,
    audiogram,
    bars,
    batch,
    beats,
    bench,
    blocks,
    captions,
    clean,
    code_block,
    compare,
    completion,
    config,
    console,
    contrast,
    cover,
    cut,
    delivery,
    describe,
    design_import,
    export,
    flashing,
    fonts,
    footage,
    hook,
    info,
    integrations,
    kit,
    lint,
    loop,
    mask,
    match,
    matte,
    mcp,
    openings,
    overview,
    pack,
    phone,
    plugins,
    preview,
    preview_image,
    project,
    prompter,
    proxies,
    qr,
    quality,
    quiet,
    reframe,
    render,
    results,
    review,
    route,
    schedule,
    schema,
    search,
    series,
    setup,
    sfx,
    share,
    shots,
    sign,
    spell,
    split,
    status,
    stock,
    templates,
    theme,
    todo,
    verify,
    versions,
    voice,
    voice_over,
    watch,
    wave,
)
from reelskit.cli import credits as film_credits
from reelskit.cli.json_output import Parser, print_json, take_option

COMMAND_GROUPS = (
    project,
    prompter,
    schema,
    overview,
    search,
    preview,
    series,
    openings,
    todo,
    status,
    clean,
    pack,
    config,
    delivery,
    captions,
    beats,
    cut,
    footage,
    fonts,
    render,
    split,
    bench,
    mcp,
    code_block,
    route,
    watch,
    lint,
    verify,
    hook,
    export,
    kit,
    batch,
    versions,
    loop,
    flashing,
    info,
    compare,
    wave,
    audio,
    voice,
    results,
    sfx,
    contrast,
    cover,
    preview_image,
    review,
    share,
    agents,
    assets,
    theme,
    blocks,
    templates,
    shots,
    film_credits,
    qr,
    integrations,
    spell,
    design_import,
    describe,
    quality,
    plugins,
    setup,
    stock,
    schedule,
    phone,
    sign,
    voice_over,
    mask,
    audiogram,
    match,
    matte,
    reframe,
    proxies,
    bars,
)


def _version(_: argparse.Namespace) -> int:
    console.show(f"reels {__version__}", version=__version__)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser: argparse.ArgumentParser = Parser(
        prog="reels", description="Tools for vertical 9:16 reels (ZAWStudio Reels Kit)."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    loaded = installed_plugins.load()
    for group in COMMAND_GROUPS:
        group.register(commands)
    for item, plugin in loaded.commands:
        try:
            plugin.register(commands)
        except Exception as error:
            loaded.warnings.append(f"plugin {item.label} failed to load, {type(error).__name__} ({error})")
    completion.register(commands, parser)
    commands.add_parser("version", help="show the version").set_defaults(handler=_version)
    return parser


def _run(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)
    try:
        for note in (*defaults.load().warnings, *installed_plugins.current().warnings):
            console.warning(note)
        with console.cue_warnings():
            code: int = args.handler(args)
    except KeyboardInterrupt:
        console.warning("stopped by the user")
        return 130
    except (RuntimeError, ValueError, OSError) as error:
        console.error(error)
        return 2
    return code


def main(argv: list[str] | None = None) -> int:
    """Run the CLI. Output is forced to UTF-8 because Windows consoles may default to cp1252."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    as_json, arguments = take_option(sys.argv[1:] if argv is None else argv)
    only_problems, arguments = take_option(arguments, quiet.OPTION, quiet.SHORTEST)
    command = partial(_run, arguments)
    if as_json:
        return print_json(command)
    return quiet.run(command) if only_problems else command()
