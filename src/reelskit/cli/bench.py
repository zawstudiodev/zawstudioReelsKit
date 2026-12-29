"""``reels bench``: how fast this computer renders, and with how many workers."""

from __future__ import annotations

import argparse
import json
import os
import time
from dataclasses import asdict
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.delivery.output import replacing
from reelskit.delivery.profiles import QUALITIES
from reelskit.motion import bench
from reelskit.project import workspace

BUDGET = 105


def _numbers(text: str) -> list[int]:
    numbers = [int(part) for part in text.split(",")]
    if not all(1 <= number <= 64 for number in numbers):
        raise argparse.ArgumentTypeError("use whole numbers from 1 to 64")
    return numbers


def _qualities(text: str) -> list[str]:
    names = text.split(",")
    if unknown := [name for name in names if name not in QUALITIES]:
        raise argparse.ArgumentTypeError(f"unknown quality {unknown[0]}, use {', '.join(QUALITIES)}")
    return names


def measure(args: argparse.Namespace) -> int:
    """Render the built-in film and save the numbers. Nothing is sent anywhere."""
    old = bench.load(args.compare) if args.compare else None
    workers = args.workers or bench.worker_steps(os.cpu_count() or 1)

    def report(result: bench.Result) -> None:
        line = f"{result.quality} {result.size}, workers {result.workers}: {result.fps:.1f} fps"
        console.success(f"{line}, {result.seconds:.0f} s, {result.memory_mb} MB")

    results, skipped = bench.run(args.quality, workers, args.budget, report)
    if max(sum(result.quality == quality for result in results) for quality in args.quality) < 2:
        console.warning("only one number of workers was measured, so the recommendation compares nothing")
    if skipped:
        left = ", ".join(f"{quality} with {count}" for quality, count in skipped)
        console.warning(f"left out to stay within {args.budget:.0f} s: {left}")
    data = bench.document(results)
    out: Path = args.out or workspace.PROJECTS.parent / "bench" / f"{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    with replacing(out) as target:
        target.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    best = data["recommended_workers"]
    console.wrote(out)
    console.success(f"use {best} workers on this computer: reels config set workers {best}")
    console.provide(recommended_workers=best, results=[asdict(result) for result in results])
    if old is not None:
        rows = [
            (quality, str(count), f"{was:.1f}", f"{now:.1f}", f"{percent:+.1f}%")
            for quality, count, was, now, percent in bench.changes(old, results)
        ]
        if not rows:
            raise ValueError(f"{args.compare}: no quality and number of workers in common with this run")
        print(console.table(("quality", "workers", "old fps", "new fps", "change"), rows))
    return 0


def register(commands: Commands) -> None:
    parser = commands.add_parser("bench", help="measure the render speed of this computer with a built-in film")
    parser.add_argument("--workers", type=_numbers, help="numbers of browsers to try, such as 2,6 (default: 4,8,2,1)")
    parser.add_argument(
        "--quality", type=_qualities, default=["standard", "draft"], help="qualities to try (default: standard,draft)"
    )
    parser.add_argument("--budget", type=float, default=BUDGET, help="start no run that would pass this many seconds")
    parser.add_argument("--compare", type=Path, help="earlier result to show the difference in percent")
    parser.add_argument("--out", type=Path, help="JSON file for the result (default: work/bench/<time>.json)")
    parser.set_defaults(handler=measure)
