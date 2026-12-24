from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.project import assets, workspace


def _folder_list(names: Sequence[str], link: str) -> str:
    *rest, last = (f"{name}/" for name in names)
    return f"{', '.join(rest)} {link} {last}" if rest else last


def _warn_about_skipped_files() -> None:
    files = assets.skipped(Path.cwd() / workspace.ASSETS)
    for file in files:
        console.warning(f"skipped {file.as_posix()}, move it to {_folder_list(assets.suggested_folders(file), 'or')}")
    if files:
        count = "1 file has" if len(files) == 1 else f"{len(files)} files have"
        console.warning(
            f"{count} no entry, because the scan reads only {_folder_list(assets.scanned_folders(), 'and')}"
        )


def _verify(_: argparse.Namespace) -> int:
    root = Path.cwd() / workspace.ASSETS
    records = assets.load_manifest(root)
    return console.report(assets.verify(root, records), f"assets: {len(records)} entries match the manifest")


def _scan(_: argparse.Namespace) -> int:
    workspace.prepare(Path.cwd())
    _warn_about_skipped_files()
    root = Path.cwd() / workspace.ASSETS
    records = assets.scan(root)
    assets.save_manifest(root, records)
    console.success(f"saved {len(records)} entries. Fill in the license and source fields by hand.")
    return 0


def register(commands: Commands) -> None:
    group = commands.add_parser("assets", help="shared assets in work/assets")
    actions = group.add_subparsers(dest="action", required=True)
    actions.add_parser("verify", help="check the manifest and SHA-256 sums").set_defaults(handler=_verify)
    actions.add_parser("scan", help="build the manifest from files in work/assets").set_defaults(handler=_scan)
