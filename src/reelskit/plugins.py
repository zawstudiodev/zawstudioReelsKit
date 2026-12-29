"""Plugins from other installed packages. A plugin runs its own code, so only the packages in ``REELS_PLUGINS`` load."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping, MutableMapping
from dataclasses import dataclass, field
from importlib.metadata import EntryPoint, entry_points
from pathlib import Path
from typing import Any, Protocol

from reelskit.film.providers import PROVIDERS, RenderProvider

API_VERSION = 1
ENABLE_VARIABLE = "REELS_PLUGINS"
PROVIDER_GROUP = "reelskit.providers"
CHECK_GROUP = "reelskit.checks"
COMMAND_GROUP = "reelskit.commands"
GROUPS = (PROVIDER_GROUP, CHECK_GROUP, COMMAND_GROUP)


class Check(Protocol):
    api_version: int

    def check(self, project: Path) -> list[str]:
        """Return the warnings for the project."""


class Command(Protocol):
    api_version: int

    def register(self, commands: Any) -> None:
        """Add the commands of the plugin."""


@dataclass(frozen=True, slots=True)
class Found:
    """One entry point of an installed package. Looking for it does not import the package."""

    group: str
    name: str
    package: str
    version: str
    entry: EntryPoint = field(repr=False)

    @property
    def label(self) -> str:
        return f"{self.name} from {self.package} {self.version}"


@dataclass(slots=True)
class Loaded:
    providers: dict[str, Found] = field(default_factory=dict)
    checks: list[tuple[Found, Check]] = field(default_factory=list)
    commands: list[tuple[Found, Command]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def normal(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name.strip()).lower()


def enabled(environ: Mapping[str, str] = os.environ) -> frozenset[str]:
    return frozenset(normal(name) for name in environ.get(ENABLE_VARIABLE, "").split(",") if name.strip())


def installed() -> list[Found]:
    found = [
        Found(group, entry.name, entry.dist.name, entry.dist.version, entry)
        for group in GROUPS
        for entry in entry_points(group=group)
        if entry.dist is not None
    ]
    return sorted(found, key=lambda item: (item.package, item.group, item.name))


def _take(item: Found, loaded: Loaded, providers: MutableMapping[str, RenderProvider]) -> None:
    plugin: Any = item.entry.load()
    if (version := getattr(plugin, "api_version", None)) != API_VERSION:
        loaded.warnings.append(
            f"plugin {item.label} was not loaded, it has interface version {version} and not {API_VERSION}"
        )
        return
    if item.group == PROVIDER_GROUP:
        if item.name in providers:
            loaded.warnings.append(
                f"plugin {item.label} was not loaded, {item.name} already exists and a plugin cannot replace it"
            )
            return
        if plugin.name != item.name or not all(
            callable(getattr(plugin, method, None)) for method in ("available", "render", "still", "stills")
        ):
            raise TypeError("it does not follow the provider interface")
        providers[item.name] = plugin
        loaded.providers[item.name] = item
        return
    method = "check" if item.group == CHECK_GROUP else "register"
    if not callable(getattr(plugin, method, None)):
        raise TypeError(f"it has no {method}()")
    if item.group == CHECK_GROUP:
        loaded.checks.append((item, plugin))
    else:
        loaded.commands.append((item, plugin))


_current = Loaded()


def current() -> Loaded:
    return _current


def load(providers: MutableMapping[str, RenderProvider] = PROVIDERS) -> Loaded:
    """Import the enabled plugins and add their providers. One that fails leaves a warning, and the rest go on."""
    global _current
    for name in _current.providers:
        providers.pop(name, None)
    _current = loaded = Loaded()
    wanted = enabled()
    if not wanted:
        return loaded
    found = installed()
    for name in sorted(wanted - {normal(item.package) for item in found}):
        loaded.warnings.append(f"no installed plugin package has the name {name}, look at `reels plugins`")
    for item in found:
        if normal(item.package) not in wanted:
            continue
        try:
            _take(item, loaded, providers)
        except Exception as error:
            loaded.warnings.append(f"plugin {item.label} failed to load, {type(error).__name__} ({error})")
    return loaded


def check_project(project: Path) -> tuple[list[str], list[str]]:
    """Run the checks of the loaded plugins. Return which ran and their problems, a failed check among them."""
    ran: list[str] = []
    problems: list[str] = []
    for item, plugin in _current.checks:
        ran.append(item.label)
        try:
            problems += [f"the plugin {item.name} found a problem ({problem})" for problem in plugin.check(project)]
        except Exception as error:
            problems.append(
                f"the plugin {item.name} found a problem (its check failed, {type(error).__name__}, {error})"
            )
    return ran, problems
