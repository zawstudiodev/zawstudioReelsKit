from __future__ import annotations

import argparse
from collections.abc import Callable, Collection, Sequence
from functools import partial
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.film.providers import PROVIDERS, from_plugin, get_provider
from reelskit.plugins import GROUPS, Kind, Plugin, PluginError, check_problems, installed, require_single

type Handler = Callable[[argparse.Namespace], int]


def _described(plugin: Plugin) -> dict[str, str]:
    return {"kind": plugin.kind, "name": plugin.name, "package": plugin.package, "version": plugin.version}


def _own_part(plugin: Plugin) -> PluginError:
    return plugin.error(f"the kit has its own {plugin.kind} {plugin.name}")


def name_provider(name: str) -> None:
    """Say when a plugin draws the film, and when a plugin cannot take the place of a built-in engine."""
    for plugin in installed("provider"):
        if plugin.name == name and name in PROVIDERS:
            console.warning(str(_own_part(plugin)))
        elif plugin.name == name:
            get_provider(name)
            console.show(f"The plugin {plugin} draws this film")
            console.provide(plugins=[_described(plugin)])


def project_problems(project: Path) -> list[str]:
    """Run the checks of all plugins on a project whose own files are valid. A broken plugin is only a warning."""
    problems: list[str] = []
    used: list[Plugin] = []
    for plugin in installed("check"):
        try:
            found = check_problems(plugin, project)
        except PluginError as error:
            console.warning(str(error))
            continue
        used.append(plugin)
        problems += [f"plugin {plugin.name}: {problem}" for problem in found]
        console.show(f"The plugin {plugin} looked at this project, problems: {len(found)}")
    if used:
        console.provide(plugins=[_described(plugin) for plugin in used])
    return problems


def _command(plugin: Plugin, parser: argparse.ArgumentParser) -> Handler:
    """Let the plugin describe its arguments and return the function that runs the command."""
    require_single(plugin)
    describe = plugin.load()
    with plugin.guarded("it stopped"):
        handler = describe(parser)
    if not callable(handler):
        raise plugin.error("its function must return the function that runs the command")
    return partial(_run_command, handler)


def _run_command(handler: Handler, args: argparse.Namespace) -> int:
    return int(handler(args) or 0)


def _add_commands(commands: Commands, own: Collection[str], arguments: Sequence[str]) -> None:
    """Add the commands of plugins. Only the one that the user called is loaded, and none replaces a built-in one."""
    called = next((argument for argument in arguments if not argument.startswith("-")), None)
    for plugin in installed("command"):
        if plugin.name in own:
            if plugin.name == called:
                console.warning(str(_own_part(plugin)))
            continue
        if plugin.name in commands.choices:
            continue
        parser = commands.add_parser(plugin.name, help=f"command of the plugin {plugin.package} {plugin.version}")
        if plugin.name == called:
            parser.set_defaults(handler=_command(plugin, parser))


def _missing_program(plugin: Plugin) -> str:
    """Try to load a plugin and return how to install the program that its provider needs, when it is missing."""
    require_single(plugin)
    if plugin.kind == "command":
        _command(plugin, argparse.ArgumentParser())
    elif plugin.kind == "check":
        plugin.load()
    else:
        provider = from_plugin(plugin)
        with plugin.guarded("it stopped"):
            return "" if provider.available() else provider.setup
    return ""


def _state(plugin: Plugin, own_commands: Collection[str]) -> tuple[str, str]:
    """Return the state of a plugin and what a person should know about it."""
    own: dict[Kind, Collection[str]] = {"provider": PROVIDERS, "command": own_commands}
    try:
        if plugin.name in own.get(plugin.kind, ()):
            raise _own_part(plugin)
        setup = _missing_program(plugin)
    except PluginError as error:
        return "not used", str(error)
    return ("not ready", f"the plugin {plugin} is not ready: {setup}") if setup else ("ready", "")


def _plugins(args: argparse.Namespace) -> int:
    found = [(plugin, *_state(plugin, args.own_commands)) for kind in GROUPS for plugin in installed(kind)]
    if not found:
        console.show("No plugins are installed")
        console.provide(plugins=[])
        return 0
    rows = [(plugin.name, plugin.kind, plugin.package, plugin.version, state) for plugin, state, _ in found]
    values = [_described(plugin) | {"state": state} for plugin, state, _ in found]
    console.show(console.table(("Plugin", "Kind", "Package", "Version", "State"), rows), plugins=values)
    for reason in filter(None, (reason for *_, reason in found)):
        console.warning(reason)
    return 0


def register(commands: Commands, arguments: Sequence[str]) -> None:
    """Add ``reels plugins`` and the commands of plugins. It comes last, when every command of the kit has its name."""
    command = commands.add_parser("plugins", help="show the installed plugins and whether they work")
    own = frozenset(commands.choices)
    command.set_defaults(handler=_plugins, own_commands=own)
    _add_commands(commands, own, arguments)
