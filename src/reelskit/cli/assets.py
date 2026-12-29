from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from reelskit.cli import asset_report, console, history
from reelskit.cli.arguments import Commands
from reelskit.project import ai_label, assets, origin, workspace
from reelskit.project import asset_report as usage_search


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
    console.provide(entries=len(records))
    return console.report(assets.verify(root, records), f"assets: {len(records)} entries match the manifest")


def _add(args: argparse.Namespace) -> int:
    file: Path = args.file
    kind = args.kind or assets.kind_of(file)
    if kind is None:
        raise ValueError(f"the type of {file.name} does not say its kind, add --kind, so nothing was added")
    record, copied = assets.add(Path.cwd() / workspace.ASSETS, file, kind, args.license, args.source)
    if copied:
        console.wrote(workspace.ASSETS / record.path)
    console.wrote(workspace.ASSETS / assets.MANIFEST_NAME)
    console.provide(entry=record.to_dict())
    console.success(f"added {(workspace.ASSETS / record.path).as_posix()} with the id {record.id}")
    history.record("assets_added", count=1)
    return 0


def _note(args: argparse.Namespace) -> int:
    fields = ("origin", *origin.FIELDS)
    values = {name: getattr(args, name).strip() for name in fields if getattr(args, name) is not None}
    if not values:
        raise ValueError(f"nothing to note, add at least one of --{', --'.join(fields)}")
    record = assets.note_origin(Path.cwd() / workspace.ASSETS, args.id, values)
    console.wrote(workspace.ASSETS / assets.MANIFEST_NAME)
    console.success(f"noted {', '.join(values)} of {record.id}")
    return 0


def _notes(record: assets.AssetRecord) -> str:
    shown = {name: value for name, value in record.notes.items() if name not in origin.PRIVATE_FIELDS}
    return "; ".join(f"{name}: {value}" for name, value in shown.items())


def _report_changes(result: assets.ScanResult) -> None:
    for old, new in result.moved:
        console.success(f"moved: {old} -> {new}")
    for record in result.removed:
        if record.notes:
            console.warning(
                f"removed the old entry of {record.path} ({_notes(record)}), another entry has this file now"
            )
        else:
            console.success(f"removed: {record.path}")
    for record in result.missing:
        console.warning(
            f"the scan did not find {record.path}, and no new file has the same content. "
            f"Its entry stays in {assets.MANIFEST_NAME} ({_notes(record)}): put the file back or delete the entry"
        )


def _scan(_: argparse.Namespace) -> int:
    workspace.prepare(Path.cwd())
    _warn_about_skipped_files()
    root = Path.cwd() / workspace.ASSETS
    known = {record.path for record in assets.load_manifest(root)}
    result = assets.scan(root)
    new = len({record.path for record in result.records} - known - {new for _, new in result.moved})
    assets.save_manifest(root, result.records)
    console.wrote(workspace.ASSETS / assets.MANIFEST_NAME)
    console.provide(entries=len(result.records))
    _report_changes(result)
    console.success(f"saved {len(result.records)} entries. Fill in the license and source fields by hand.")
    if new:
        history.record("assets_added", count=new)
    return 0


def _remove(args: argparse.Namespace) -> int:
    root = Path.cwd() / workspace.ASSETS
    record, file = assets.removable(root, args.id)
    path = (workspace.ASSETS / record.path).as_posix()
    use = usage_search.find_use(Path.cwd(), path, args.projects_root)
    for problem in dict.fromkeys(use.problems):
        console.warning(problem)
    if not use.projects:
        console.warning(
            f"found no projects in {workspace.PROJECTS.as_posix()}/, so the assets look unused. "
            "Add --projects-root with the folder that holds your projects"
        )
    certain, maybe = use.usage
    if certain:
        console.failure(f"{record.id} is used by {', '.join(sorted(certain))}, so it was not removed")
        return 1
    if maybe:
        console.warning(f"{record.id} may be used by {', '.join(sorted(maybe))}, look there before you delete it")
    what = f"{path} and its entry" if file.is_file() else f"the entry of the missing file {path}"
    if not args.yes and not console.confirmed(f"Delete {what}?", "nothing was removed"):
        console.show(f"kept: {path}")
        return 0
    assets.remove(root, record, file)
    console.wrote(workspace.ASSETS / assets.MANIFEST_NAME)
    console.success(f"deleted {what}")
    return 0


def register(commands: Commands) -> None:
    group = commands.add_parser("assets", help="shared assets in work/assets")
    actions = group.add_subparsers(dest="action", required=True)
    actions.add_parser("verify", help="check the manifest and SHA-256 sums").set_defaults(handler=_verify)
    actions.add_parser("scan", help="build the manifest from files in work/assets").set_defaults(handler=_scan)
    add = actions.add_parser("add", help="copy one file to work/assets and write its entry with the license")
    add.add_argument("file", type=Path, help="file to copy, it stays where it is")
    add.add_argument("--license", required=True, metavar="NAME", help='license of the file, for example "CC BY 4.0"')
    add.add_argument("--source", default="", metavar="URL", help="where the file comes from")
    add.add_argument(
        "--kind", choices=sorted(assets.KINDS), help="kind of the file (default: from its type, a picture is a photo)"
    )
    add.set_defaults(handler=_add)
    note = actions.add_parser("note", help="write how an AI tool made an asset, in its manifest entry")
    note.add_argument("id", help="id of the entry in the manifest")
    helps = {
        "tool": "program or service",
        "model": "model and its version",
        "prompt": "what you asked for, it stays in work/assets and is never printed by `reels credits`",
        "seed": "seed of the generator",
        "created": "date of the making",
        "terms": "terms of the tool that allow the use, a name or a link",
    }
    note.add_argument("--origin", choices=ai_label.ORIGINS, help="how the file came to be")
    for name in origin.FIELDS:
        note.add_argument(f"--{name}", metavar="TEXT", help=helps[name])
    note.set_defaults(handler=_note)
    remove = actions.add_parser("remove", help="delete an asset that no film uses, with its manifest entry")
    remove.add_argument("id", help="id of the entry in the manifest")
    remove.add_argument("--projects-root", type=Path, help="one more folder with projects that use the assets")
    remove.add_argument("--yes", action="store_true", help="delete without a question")
    remove.set_defaults(handler=_remove)
    asset_report.register(actions)
