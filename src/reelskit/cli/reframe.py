from __future__ import annotations

import argparse
import shutil
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

from reelskit.cli import console, guided_clips
from reelskit.cli.arguments import Commands
from reelskit.film import subject_path
from reelskit.film.clips import PROGRAMS, read_source
from reelskit.film.guide_files import FOLLOW
from reelskit.film.subject_path import Subject
from reelskit.project.face_search import MODEL, Finder, face_finder
from reelskit.project.guided_clips import Use, path_of, save
from reelskit.project.people import middle
from reelskit.project.subject_search import Found, search


def _require_programs() -> None:
    if missing := [name for name in PROGRAMS if shutil.which(name) is None]:
        raise RuntimeError(f"{' and '.join(missing)} not found in PATH, the search for faces needs them")


def _chosen(clips: dict[str, list[Use]], clip: Path | None, person: Sequence[int]) -> list[str]:
    if clip is None and person and len(clips) > 1:
        raise ValueError(f"--person belongs to one clip, name it with --clip: {', '.join(clips)}")
    return guided_clips.choose(clips, clip, FOLLOW)


@console.progress()
def _search(clips: dict[str, list[Use]], files: Sequence[str], find: Finder) -> list[Found]:
    return [search(file, read_source(Path(file).resolve()), clips[file], find) for file in files]


def _choices(found: Sequence[Found]) -> list[tuple[str, float, float, int, float, float, float]]:
    """Return a row for each person of the parts in which the author has to choose one."""
    return [
        (clip.file, shot.start, shot.end, number, round(face.x, 3), round(face.y, 3), round(face.size, 3))
        for clip in found
        for shot in clip.crowded
        for number, face in enumerate(map(middle, shot.people), start=1)
    ]


def _show(found: Sequence[Found], subjects: Sequence[Subject]) -> None:
    names = ("clip", "from", "to", "person", "x", "y", "size")
    rows = _choices(found)
    people, reframe = [dict(zip(names, row, strict=True)) for row in rows], [asdict(subject) for subject in subjects]
    if rows:
        console.show(console.table(names, [tuple(map(str, row)) for row in rows]), people=people, reframe=reframe)
    else:
        console.provide(people=people, reframe=reframe)


def _warn(clip: Found, person: Sequence[int]) -> None:
    """Say what a person has to choose or to correct in the path of a clip."""
    if clip.is_open(person):
        console.warning(
            f"{clip.file} shows several people at the same time, choose one with --person and a number of the table. "
            "The fit contain shows all of them"
        )
    elif clip.is_empty:
        console.warning(f"no face in {clip.file}, write the points of its subject by hand")
    else:
        for start, end in clip.lost(person):
            console.warning(f"no face to follow in {clip.file} from {start:g} to {end:g} s, check the crop there")


def _reframe(args: argparse.Namespace) -> int:
    _require_programs()
    clips = guided_clips.find(args.project_dir, FOLLOW)
    files = _chosen(clips, args.clip, args.person)
    path = path_of(args.project_dir, FOLLOW)
    known = subject_path.load(path).clips
    if not args.replace:
        guided_clips.require_free(path, known, files)
    found = _search(clips, files, face_finder(args.model))
    ready = [clip for clip in found if not clip.is_empty and not clip.is_open(args.person)]
    subjects = [clip.subject(args.person) for clip in ready]
    _show(found, subjects)
    for clip in found:
        _warn(clip, args.person)
    if subjects:
        save(path, subject_path.load(path).clips, subjects)
        console.success(f"{guided_clips.count(subjects)} for the crop saved in {path}")
    return 0 if len(ready) == len(found) else 1


def register(commands: Commands) -> None:
    command = commands.add_parser("reframe", help="find the faces that the crop of wide clips follows")
    command.add_argument("project_dir", type=Path)
    command.add_argument("--clip", type=Path, metavar="FILE", help="only this clip (default: all with fit follow)")
    person = "who to follow, counted from left to right: one number, or one for each part with several people"
    command.add_argument("--person", type=int, nargs="+", default=[], metavar="NUMBER", help=person)
    model = f"YuNet model that finds the faces (default: {MODEL.as_posix()})"
    command.add_argument("--model", type=Path, default=MODEL, metavar="FILE", help=model)
    command.add_argument("--replace", action="store_true", help="replace the points that the clip already has")
    command.set_defaults(handler=_reframe)
