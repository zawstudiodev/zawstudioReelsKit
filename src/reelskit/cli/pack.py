from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.cli.checks import require_engine_file
from reelskit.cli.columns import counted, file_size
from reelskit.delivery.file_type import require_type
from reelskit.delivery.freshness import RESULTS
from reelskit.project import pack, unpack
from reelskit.project.config import check_project
from reelskit.project.pack import Contents
from reelskit.project.scaffold import run_folder


def _output(args: argparse.Namespace) -> Path:
    """Return the file to write. In the project itself it would become a part of the next package."""
    project = args.project_dir.resolve()
    out: Path = args.out or args.project_dir / RESULTS / f"{project.name}.zip"
    require_type(out, ".zip")
    if out.resolve().is_relative_to(project) and not out.resolve().is_relative_to(project / RESULTS):
        raise ValueError(
            f"{out} would become a part of the next package, choose a place outside of the project or in {RESULTS}/"
        )
    return out


def _show(found: Contents) -> None:
    """Show every file with its license before anything is written."""
    sizes = {path: file.stat().st_size for path, file in found.files.items()}
    sizes |= {path: len(content) for path, content in found.manifests.items()}
    rows = [(file_size(size), found.license(path), path) for path, size in sizes.items()]
    console.show(
        console.table(("Size", "License", "File"), rows),
        project=found.project,
        files=[{"path": path, "bytes": size, "license": found.license(path)} for path, size in sizes.items()],
        left_out=found.left_out,
    )


def _warn(project: Path, found: Contents) -> None:
    if problems := check_project(project):
        console.warning(
            f"`reels check` finds {counted(len(problems), 'problem')} in this project, "
            "so the film may not render on another computer"
        )
    for path in found.skipped:
        console.warning(f"{path} stays here, because it looks like a secret or an old copy")
    for note in pack.rights_notes(found):
        console.warning(note)


def _pack(args: argparse.Namespace) -> int:
    project: Path = args.project_dir
    require_engine_file(project)
    out = _output(args)
    found = pack.contents(project, run_folder(project), [path.as_posix() for path in args.leave_out])
    _show(found)
    _warn(project, found)
    count = counted(len(found.files) + len(found.manifests), "file")
    if not args.yes and not console.confirmed(f"Pack {count}?", "nothing was written"):
        console.show("Nothing was written.")
        return 0
    pack.write(found, out)
    console.success(f"saved the package, {count}, {file_size(out.stat().st_size)}: {out}")
    return 0


def _may_replace(changed: Sequence[str], yes: bool) -> bool:
    if not changed or yes:
        return True
    console.show("these files are already here with other contents:\n" + "\n".join(changed))
    return console.confirmed(f"Replace {counted(len(changed), 'file')} of yours?", "nothing was written")


def _report(steps: unpack.Plan, project: Path, missing: Sequence[str]) -> None:
    for path in missing:
        console.warning(f"{path} was left out by the sender, put your own copy there")
    for path in steps.manifests:
        console.success(f"{path} has new entries from the package, your own ones stay")
    counts = {"new": len(steps.new), "replaced": len(steps.changed), "already here": len(steps.same)}
    numbers = ", ".join(f"{count} {name}" for name, count in counts.items() if count)
    console.success(f"unpacked, {numbers}: {project}. Next step: reels check {project}")


def _unpack(args: argparse.Namespace) -> int:
    target: Path = args.into
    with unpack.opened(args.file) as package:
        steps = unpack.plan(package, target)
        project = target / package.index.project
        console.provide(
            project=project, new=steps.new, same=steps.same, changed=steps.changed, left_out=package.index.left_out
        )
        if not _may_replace(steps.changed, args.yes):
            console.show("Nothing was written.")
            return 0
        unpack.extract(package, steps, target)
        missing = [path for path in package.index.left_out if not (target / path).is_file()]
    for path in (*steps.new, *steps.changed, *steps.manifests):
        console.wrote(target / path)
    _report(steps, project, missing)
    return 0


def register(commands: Commands) -> None:
    command = commands.add_parser("pack", help="pack a project and the shared files that it uses into one ZIP file")
    command.add_argument("project_dir", type=Path)
    command.add_argument("--out", type=Path, help="save the package to this .zip file")
    command.add_argument(
        "--leave-out",
        action="append",
        type=Path,
        default=[],
        metavar="PATH",
        help="do not pack this file from the list, for example a font whose license forbids it. Can be repeated",
    )
    command.add_argument("--yes", action="store_true", help="pack without a question")
    command.set_defaults(handler=_pack)
    command = commands.add_parser("unpack", help="check a package from `reels pack` and unpack it")
    command.add_argument("file", type=Path)
    command.add_argument("--into", type=Path, default=Path(), metavar="FOLDER", help="default: the current folder")
    command.add_argument("--yes", action="store_true", help="replace files of the same name without a question")
    command.set_defaults(handler=_unpack)
