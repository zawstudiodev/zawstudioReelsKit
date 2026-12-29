from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.cli.checks import require_engine_file
from reelskit.delivery import hook
from reelskit.project import openings
from reelskit.project.results import claim_results
from reelskit.standards import HOOK_S, OPENING_RENDER_TIMEOUT_S
from reelskit.work_folder import work_folder

FOLDER = "openings"


def _render(project: Path, values: Path, out: Path) -> None:
    command = [sys.executable, "-m", "reelskit", "render", str(project), "--params", str(values)]
    command += ["--from", "0", "--to", f"{HOOK_S:g}", "--quality", "draft", "--out", str(out)]
    done = subprocess.run(command, capture_output=True, timeout=OPENING_RENDER_TIMEOUT_S, check=False)
    if done.returncode:
        said = done.stderr.decode("utf-8", "replace").strip() or done.stdout.decode("utf-8", "replace").strip()
        raise RuntimeError(f"cannot render the opening {out.stem}: {said}")


def _summary(start: hook.Start) -> str:
    sound = "no sound" if start.first_sound_s is None else f"first sound at {start.first_sound_s:g} s"
    picture = f"moves in {start.moving_share:.0%} of the time, {len(start.changes)} picture changes"
    return f"{picture}, {sound}" + (", stands still in the first second" if start.still_start else "")


def _openings(args: argparse.Namespace) -> int:
    project: Path = args.project_dir
    require_engine_file(project)
    listed = openings.load(project)
    folder = claim_results(project) / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    found = []
    with work_folder("reels-openings-") as work:
        for opening in listed:
            values = work / f"{opening.name}.json"
            values.write_text(json.dumps(dict(opening.params)), encoding="utf-8")
            out = folder / f"{opening.name}.mp4"
            _render(project, values, out)
            start = hook.measure(out)
            strip = hook.save_strip(out, folder / f"{opening.name}.png")
            found.append({"name": opening.name, "film": str(out), "strip": str(strip), "hook": asdict(start)})
            console.show(f"{opening.name}: {_summary(start)}")
            console.show(f"  {out}")
            console.show(f"  {strip}")
    console.provide(openings=found)
    console.show("Numbers cannot tell which opening holds a viewer better, watch each one and choose")
    return 0


def register(commands: Commands) -> None:
    command = commands.add_parser("openings", help=f"render the first {HOOK_S:g} seconds with each listed opening")
    command.add_argument("project_dir", type=Path)
    command.set_defaults(handler=_openings)
