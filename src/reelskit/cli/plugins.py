from __future__ import annotations

import argparse

from reelskit import plugins
from reelskit.cli import console
from reelskit.cli.arguments import Commands


def _plugins(_: argparse.Namespace) -> int:
    found, wanted = plugins.installed(), plugins.enabled()
    rows = [
        {
            "package": item.package,
            "version": item.version,
            "group": item.group,
            "name": item.name,
            "enabled": plugins.normal(item.package) in wanted,
        }
        for item in found
    ]
    console.provide(plugins=rows, interface_version=plugins.API_VERSION)
    if not found:
        console.show("no plugins are installed")
        return 0
    cells = [
        (
            str(row["package"]),
            str(row["version"]),
            str(row["group"]),
            str(row["name"]),
            "on" if row["enabled"] else "off",
        )
        for row in rows
    ]
    console.show(console.table(("package", "version", "group", "name", "state"), cells), plugins=rows)
    console.show(f"A plugin runs code on this computer. Turn on the packages you trust in {plugins.ENABLE_VARIABLE}.")
    return 0


def register(commands: Commands) -> None:
    command = commands.add_parser("plugins", help="show the installed plugins and which are turned on")
    command.set_defaults(handler=_plugins)
