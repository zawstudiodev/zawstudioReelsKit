from __future__ import annotations

import argparse
from pathlib import Path

from reelskit import defaults
from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.cli.columns import size_text
from reelskit.project import pack, workspace

PACKS = workspace.WORK / "packs"
CODE_WARNING = (
    "a pack can hold code, such as score.py or the script of a page, that runs on your computer when the film is "
    "rendered. Unpack only a pack from a person you trust"
)


def _pack(args: argparse.Namespace) -> int:
    output = defaults.load().values["output"].value
    planned = pack.plan(args.project_dir, Path.cwd(), Path(str(output)) if output else None)
    target: Path = args.output or PACKS / f"{Path(planned.project).name}{pack.SUFFIX}"
    if target.exists():
        raise ValueError(f"{target} already exists, choose another name with --output")
    lines = [f"  {item.path}  {size_text(item.size)}" for item in planned.items]
    console.show("\n".join([f"These files go into the pack, {size_text(planned.size)} in all:", *lines]))
    for path, reason in planned.left_out:
        console.warning(f"left out {path}: {reason}")
    for warning in planned.warnings:
        console.warning(warning)
    console.provide(
        files=[{"path": item.path, "bytes": item.size} for item in planned.items],
        left_out=[{"path": path, "reason": reason} for path, reason in planned.left_out],
    )
    if not args.yes and not console.confirmed("Write the pack with these files?", "nothing was packed"):
        console.warning("nothing was packed")
        return 1
    pack.write(planned, target)
    console.success(f"saved the pack: {target}")
    return 0


def _unpack(args: argparse.Namespace) -> int:
    file: Path = args.pack
    if not file.is_file():
        raise FileNotFoundError(f"no such file: {file}")
    content = pack.read(file)
    differ = pack.differing(content, Path.cwd())
    lines = [f"  {path}  {size_text(size)}" for path, (size, _) in content.files.items()]
    console.show("\n".join([f"The pack holds {content.project} and these files:", *lines]))
    console.warning(CODE_WARNING)
    if code := list(pack.code_files(content)):
        console.warning(f"this pack holds code in {', '.join(code)}")
    for path in differ:
        console.warning(f"{path} is already here with other content")
    console.provide(files=list(content.files), differ=differ)
    if not args.yes and not console.confirmed("Unpack these files?", "nothing was unpacked"):
        console.warning("nothing was unpacked")
        return 1
    replace = bool(differ) and args.overwrite
    if differ and not args.overwrite and not args.yes:
        replace = console.confirmed(f"Replace your {len(differ)} files that differ?", "nothing was unpacked")
    written = pack.unpack(file, content, Path.cwd(), differ if replace else [])
    workspace.prepare(Path.cwd())
    for path in written:
        console.wrote(Path(path))
    if differ and not replace:
        console.warning(f"kept your {len(differ)} files that differ, add --overwrite to replace them")
    console.success(f"unpacked {len(written)} files of {content.project}")
    console.success(f"next, run reels check {content.project}")
    return 0


def register(commands: Commands) -> None:
    packer = commands.add_parser("pack", help="put a project and the assets it uses into one file for another computer")
    packer.add_argument("project_dir", type=Path, help="a project in work/projects")
    packer.add_argument("--output", type=Path, help="name of the file (default: work/packs/<project>.reelpack.zip)")
    packer.add_argument("--yes", action="store_true", help="write the pack without asking")
    packer.set_defaults(handler=_pack)
    unpacker = commands.add_parser("unpack", help="put the files of a pack into work/")
    unpacker.add_argument("pack", type=Path, help="a file that `reels pack` wrote")
    unpacker.add_argument("--yes", action="store_true", help="unpack without asking, files that differ stay")
    unpacker.add_argument("--overwrite", action="store_true", help="replace your files that differ from the pack")
    unpacker.set_defaults(handler=_unpack)
