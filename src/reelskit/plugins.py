"""Parts of the kit that come from other installed Python packages, found through their entry points.

A plugin is code of its author with every right of the user. The kit never installs one, and it runs the code of a
plugin only when a command needs that plugin.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from importlib.metadata import EntryPoint, entry_points
from pathlib import Path
from typing import Any, Literal

type Kind = Literal["provider", "check", "command"]
type ProjectCheck = Callable[[Path], Iterable[str]]

INTERFACE = 1
CONSTANT = "REELSKIT_INTERFACE"
GROUPS: dict[Kind, str] = {
    "provider": "reelskit.providers",
    "check": "reelskit.checks",
    "command": "reelskit.commands",
}


class PluginError(ValueError):
    """A plugin that cannot be used. The message names the plugin and the reason."""


@dataclass(frozen=True, slots=True)
class Plugin:
    kind: Kind
    name: str
    package: str
    version: str
    entry: EntryPoint

    def __str__(self) -> str:
        return f"{self.kind} {self.name} from {self.package} {self.version}"

    def error(self, reason: str) -> PluginError:
        return PluginError(f"the plugin {self} is not used: {reason}")

    @contextmanager
    def guarded(self, happened: str) -> Iterator[None]:
        """Turn every mistake in the code of the plugin into a ``PluginError``, so the kit can go on without it."""
        try:
            yield
        except (Exception, SystemExit) as error:
            raise self.error(f"{happened}, {type(error).__name__}: {error}") from error

    def load(self) -> Any:
        """Run the code of the plugin and return its object. The version comes first, so a newer plugin says so."""
        with self.guarded("it does not load"):
            found = getattr(importlib.import_module(self.entry.module), CONSTANT, None)
            if found == INTERFACE:
                return self.entry.load()
        if found is None:
            raise self.error(f"its module {self.entry.module} does not set {CONSTANT}")
        raise self.error(f"it is made for plugin interface {found}, and this version of the kit has {INTERFACE}")


def _described(kind: Kind, entry: EntryPoint) -> Plugin:
    package, version = (entry.dist.name, entry.dist.version) if entry.dist else ("an unknown package", "")
    return Plugin(kind, entry.name, package, version, entry)


def installed(kind: Kind) -> list[Plugin]:
    """Return the plugins of one kind by name, without running their code."""
    found = (_described(kind, entry) for entry in entry_points(group=GROUPS[kind]))
    return sorted(found, key=lambda plugin: (plugin.name, plugin.package))


def rivals(plugin: Plugin) -> list[Plugin]:
    """Return the other plugins of the same kind and name. Nobody can tell which one the user wants."""
    return [other for other in installed(plugin.kind) if other.name == plugin.name and other != plugin]


def require_single(plugin: Plugin) -> None:
    if others := rivals(plugin):
        packages = " and ".join(f"{other.package} {other.version}" for other in others)
        raise plugin.error(f"{packages} has the same name, uninstall one of them")


def find(kind: Kind, name: str) -> Plugin | None:
    """Return the only plugin with this name, or None when there is none."""
    plugin = next((plugin for plugin in installed(kind) if plugin.name == name), None)
    if plugin is not None:
        require_single(plugin)
    return plugin


def check_problems(plugin: Plugin, project: Path) -> list[str]:
    require_single(plugin)
    check: ProjectCheck = plugin.load()
    with plugin.guarded("it stopped"):
        found = check(project)
        if isinstance(found, str):
            raise TypeError("a check returns a list of texts, not one text")
        return [str(problem) for problem in found]
