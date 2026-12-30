from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.delivery.output import replacing
from reelskit.film.grade_match import comparison, matching, sample
from reelskit.film.look import Grade
from reelskit.schema import read_object


def write_grade(film: Path, clip: Path, grade: Grade, root: Path) -> int:
    """Give the grade to every scene of ``film.json`` that shows the clip, and return how many there are."""
    data = read_object(film)
    scenes: Sequence[object] = data["scenes"] if isinstance(data.get("scenes"), list) else []
    wanted = clip.resolve()
    changed = 0
    for scene in scenes:
        own = scene.get("clip") if isinstance(scene, dict) else None
        if isinstance(own, dict) and (root / str(own.get("file"))).resolve() == wanted:
            own["grade"] = asdict(grade)
            changed += 1
    if not changed:
        raise ValueError(f"no scene of {film.name} shows the clip {clip.name}")
    with replacing(film) as temporary:
        temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return changed


def _match(args: argparse.Namespace) -> int:
    source: Path = args.clip
    target: Path = args.to
    grade = matching(sample(source), sample(target))
    values = ", ".join(f"{name} {value:g}" for name, value in asdict(grade).items())
    console.show(f"grade: {values}", grade=asdict(grade))
    if args.sheet:
        args.sheet.parent.mkdir(parents=True, exist_ok=True)
        with replacing(args.sheet) as temporary:
            comparison(source, target, grade, temporary)
        console.success(f"before, after and target saved: {args.sheet}")
        console.wrote(args.sheet)
    if args.project is None:
        console.show("Nothing is written. Add --project <folder> to save the grade in its film.json.")
        return 0
    film = args.project / "data" / "film.json"
    changed = write_grade(film, source, grade, Path.cwd())
    console.success(f"grade written to {changed} scene(s): {film}")
    console.wrote(film)
    return 0


def register(commands: Commands) -> None:
    parser = commands.add_parser("match", help="match the colors of a clip to another clip")
    parser.add_argument("clip", type=Path, help="clip to correct")
    parser.add_argument("--to", type=Path, required=True, help="clip with the colors to reach")
    parser.add_argument("--project", type=Path, help="project whose data/film.json gets the grade")
    parser.add_argument("--sheet", type=Path, help="picture that shows before, after and the target")
    parser.set_defaults(handler=_match)
