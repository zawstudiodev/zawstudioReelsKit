from __future__ import annotations

import argparse
import shutil
from dataclasses import asdict
from pathlib import Path

from reelskit.cli import checks, console
from reelskit.cli.arguments import Commands
from reelskit.delivery import compare
from reelskit.delivery.file_type import require_type
from reelskit.delivery.output import replacing
from reelskit.project.captions import clock
from reelskit.sound.meter import NoLoudnessError, measure

REFERENCE = "reference.mp4"


def _loudness(file: Path, sound: str) -> float | None:
    if not sound:
        return None
    try:
        return measure(file).integrated
    except NoLoudnessError:
        return None


def _read(file: Path) -> compare.Film:
    film = compare.read_film(file)
    return compare.read_film(file, _loudness(file, film.sound))


def _save_reference(project: Path) -> int:
    film = checks.find_film(project)
    reference = project / REFERENCE
    with replacing(reference) as copy:
        shutil.copyfile(film, copy)
    console.success(f"saved the reference film: {reference}")
    return 0


def _films(args: argparse.Namespace) -> tuple[Path, Path]:
    """Return the two films. One project alone is compared with its reference film."""
    if args.second is not None:
        return checks.find_film(args.first), checks.find_film(args.second)
    if not args.first.is_dir():
        raise ValueError("name two films, or a project that has a reference film")
    reference = args.first / REFERENCE
    if not reference.is_file():
        raise FileNotFoundError(f"there is no {reference}, save one with --save-reference")
    return reference, checks.find_film(args.first)


def _compare(args: argparse.Namespace) -> int:
    if args.save_reference:
        if args.second is not None or not args.first.is_dir():
            raise ValueError("--save-reference takes one project")
        return _save_reference(args.first)
    first, second = _films(args)
    out: Path = args.out or second.with_name(f"{second.stem}.compare.png")
    require_type(out, ".png")
    one, two = _read(first), _read(second)
    facts = compare.fact_differences(one, two)
    found = compare.picture_differences(first, second, one)
    console.provide(
        first=asdict(one),
        second=asdict(two),
        differences=facts,
        moments=[{"start_s": round(span.start, 3), "end_s": round(span.end, 3), "ssim": span.ssim} for span in found],
    )
    for fact in facts:
        console.failure(f"the films differ in {fact}")
    for span in found:
        console.failure(f"the picture differs from {clock(span.start)} to {clock(span.end)}, SSIM {span.ssim:.3f}")
    if found:
        console.success(f"saved the biggest differences: {compare.save_sheet(first, second, one, found, out)}")
    if facts or found:
        return 1
    console.success(f"no difference in picture, length, loudness or format: {second}")
    return 0


def register(commands: Commands) -> None:
    command = commands.add_parser("compare", help="find where two films differ, the exit code is 1 when they do")
    command.add_argument("first", type=Path, help="film or project folder")
    command.add_argument("second", type=Path, nargs="?", help="default: compare the project with its reference film")
    command.add_argument("--out", type=Path, help="PNG sheet of the differences (default: <second>.compare.png)")
    command.add_argument(
        "--save-reference", action="store_true", help="keep the film of the project as its reference film"
    )
    command.set_defaults(handler=_compare)
