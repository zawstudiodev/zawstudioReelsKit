from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.delivery.output import replacing
from reelskit.film.clips import read_source
from reelskit.film.reframe import PERSONS, camera_path, face_detector, find_faces, subject
from reelskit.schema import read_object
from reelskit.standards import FOLLOW_SHAPE

PATH_FILE = Path("data") / "reframe.json"


def _write(file: Path, data: object) -> None:
    with replacing(file) as temporary:
        temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    console.wrote(file)


def use_path(film: Path, clip: Path, path: Path, root: Path) -> int:
    """Let every scene of ``film.json`` that shows the clip follow the path, and return how many there are."""
    data = read_object(film)
    scenes: Sequence[object] = data["scenes"] if isinstance(data.get("scenes"), list) else []
    changed = 0
    for scene in scenes:
        own = scene.get("clip") if isinstance(scene, dict) else None
        if isinstance(own, dict) and (root / str(own.get("file"))).resolve() == clip.resolve():
            own["fit"] = "follow"
            own["reframe"] = path.resolve().relative_to(root.resolve()).as_posix()
            changed += 1
    if changed:
        _write(film, data)
    return changed


def _names(film: Path, clip: Path, root: Path) -> str:
    scenes = read_object(film).get("scenes")
    for scene in scenes if isinstance(scenes, list) else []:
        own = scene.get("clip") if isinstance(scene, dict) else None
        if isinstance(own, dict) and (root / str(own.get("file"))).resolve() == clip.resolve():
            return str(own["file"])
    raise ValueError(f"no scene of {film.name} shows the clip {clip.name}")


def _reframe(args: argparse.Namespace) -> int:
    root = Path.cwd()
    clip: Path = args.clip
    film = args.project / "data" / "film.json"
    target = args.project / PATH_FILE
    name = _names(film, clip, root)
    data = read_object(target) if target.is_file() else {}
    clips = data.setdefault("clips", {})
    if name in clips and not args.replace:
        console.show(f"The path of {name} is already saved and stays. Add --replace to find it again.")
    else:
        width, height = read_source(clip).upright_size
        seen = subject(find_faces(clip, face_detector()), width, args.person)
        clips[name] = camera_path(seen, min(width, height * FOLLOW_SHAPE))
        _write(target, data)
        console.success(f"path with {len(clips[name])} points saved: {target}")
    changed = use_path(film, clip, target, root)
    console.success(f"{changed} scene(s) follow the path: {film}")
    return 0


def register(commands: Commands) -> None:
    parser = commands.add_parser("reframe", help="follow the person when a wide clip fills a narrow frame")
    parser.add_argument("clip", type=Path, help="clip that a scene of the film shows")
    parser.add_argument("--project", type=Path, required=True, help="project that gets data/reframe.json")
    parser.add_argument("--person", choices=PERSONS, help="whom to follow when the clip shows two people")
    parser.add_argument("--replace", action="store_true", help="find the path again, also over your corrections")
    parser.set_defaults(handler=_reframe)
