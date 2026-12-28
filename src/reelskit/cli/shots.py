from __future__ import annotations

import argparse
from dataclasses import asdict
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.delivery.output import replacing
from reelskit.delivery.settings import own_ratio, planned_size, read_json
from reelskit.project import shots, workspace

PLAN = Path("out") / "shooting-plan.md"


def _shape(project: Path) -> str:
    path = project / "data" / "reel.json"
    config = read_json(path) if path.is_file() else {}
    ratio = own_ratio(config)
    size = planned_size(config, ratio)
    return f"{ratio.name} at {size.width}x{size.height} or more"


def _shots(args: argparse.Namespace) -> int:
    project: Path = args.project_dir
    found = shots.shots(project, [Path.cwd() / workspace.ASSETS, project / "assets"])
    rows = [(shot.need, shot.status, ", ".join(shot.assets)) for shot in found]
    console.show(console.table(("need", "status", "assets"), rows), shots=[asdict(shot) for shot in found])
    missing = [shot for shot in found if shot.status == shots.MISSING]
    if not missing:
        console.success("nothing is missing")
        return 0
    target: Path = args.out or project / PLAN
    target.parent.mkdir(parents=True, exist_ok=True)
    with replacing(target) as temporary:
        temporary.write_text(shots.plan(missing, _shape(project)), encoding="utf-8")
    console.success(f"shooting plan for {len(missing)} missing shots saved: {target}")
    console.wrote(target)
    return 0


def register(commands: Commands) -> None:
    parser = commands.add_parser("shots", help="compare the needs of a storyboard with the assets and plan the rest")
    parser.add_argument("project_dir", type=Path, help="folder of the project with data/storyboard.json")
    parser.add_argument("--out", type=Path, help=f"file for the shooting plan (default: {PLAN.as_posix()})")
    parser.set_defaults(handler=_shots)
