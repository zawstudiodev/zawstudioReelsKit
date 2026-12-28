from __future__ import annotations

import argparse
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.cli.checks import require_engine_file, require_renderable
from reelskit.motion import spec as motion
from reelskit.motion.verify import compare
from reelskit.project.results import claim_results

DIFFERENCE = "verify.png"


def _verify(args: argparse.Namespace) -> int:
    project: Path = args.project_dir
    path = require_engine_file(project)
    if path.name != "motion.json":
        raise FileNotFoundError(
            f"reels verify looks at an animated film, and there is no {path.with_name('motion.json')}"
        )
    spec = motion.load_spec(path)
    require_renderable(spec)
    result = compare(spec, Path.cwd(), claim_results(project) / DIFFERENCE)
    console.provide(
        moments=result.moments,
        first_different_s=result.first_different,
        small_difference_s=result.small,
        picture=None if result.picture is None else str(result.picture),
    )
    if result.first_different is not None:
        console.failure(
            f"the frame at {result.first_different:.2f} s differs between two browsers and drawing orders, "
            f"see {result.picture}. Draw everything from the time that update(t) gets, `reels lint` can find the cause"
        )
        return 1
    if result.small:
        times = ", ".join(f"{second:.2f}" for second in result.small)
        console.show(f"Small differences that the browser makes at edges were allowed at {times} s")
    console.success(f"the {len(result.moments)} checked frames are the same in two browsers and two drawing orders")
    return 0


def register(commands: Commands) -> None:
    command = commands.add_parser("verify", help="draw frames of an animated film twice and compare them")
    command.add_argument("project_dir", type=Path)
    command.set_defaults(handler=_verify)
