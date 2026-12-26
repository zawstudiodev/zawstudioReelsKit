"""Finds the picture files that captions name with ``:name:``. The kit brings no pictures of its own."""

from __future__ import annotations

import json
import os
from collections.abc import Sequence
from pathlib import Path
from urllib.parse import quote

from reelskit.motion.access import project_folder
from reelskit.project import caption_marks
from reelskit.project.captions import Caption
from reelskit.project.workspace import ASSETS

FOLDER = Path("assets") / "emoji"
SHARED_FOLDER = ASSETS / "photos" / "emoji"
TYPES = (".svg", ".png", ".webp")


def _in_folder(folder: Path) -> dict[str, Path]:
    files = [file for file in folder.iterdir() if file.suffix.lower() in TYPES] if folder.is_dir() else []
    files.sort(key=lambda file: TYPES.index(file.suffix.lower()), reverse=True)
    return {file.stem.lower(): file for file in files}


def find(root: Path, project: Path | None) -> dict[str, str]:
    """Return the pictures by name, as paths from the root. A picture of the project replaces a shared one."""
    root = Path(os.path.abspath(root))
    folders = [root / SHARED_FOLDER] + ([] if project is None else [Path(os.path.abspath(root / project / FOLDER))])
    found = {name: file for folder in folders for name, file in _in_folder(folder).items()}
    return {name: file.relative_to(root).as_posix() for name, file in found.items() if file.is_relative_to(root)}


def page_script(root: Path, page: str) -> str:
    """Return the code that tells a film page the address of every picture, or no code without pictures."""
    files = find(root, project_folder(root, page))
    addresses = {name: f"/{quote(file)}" for name, file in files.items()}
    return f"window.captionPictures = {json.dumps(addresses)};" if addresses else ""


def named_files(text: str, source: Path, root: Path) -> list[str]:
    """Return the pictures that a file with this text names, as addresses from the root."""
    names = caption_marks.pictures(text)
    root, source = (Path(os.path.abspath(path)) for path in (root, source))
    if not names or not source.is_relative_to(root):
        return []
    files = find(root, project_folder(root, source.relative_to(root).as_posix()))
    return [f"/{files[name]}" for name in dict.fromkeys(names) if name in files]


def _named(captions: Sequence[Caption]) -> dict[str, int]:
    """Return every name with the number of the first caption that uses it."""
    numbers: dict[str, int] = {}
    for number, caption in enumerate(captions, start=1):
        for name in caption_marks.pictures(caption.text):
            numbers.setdefault(name, number)
    return numbers


def left_out(captions: Sequence[Caption]) -> list[str]:
    """Say which pictures a text film leaves out, because ffmpeg writes only the letters of a font."""
    names = ", ".join(f":{name}:" for name in _named(captions))
    return [f"a text film shows no pictures in its captions, so it leaves out {names}"] if names else []


def problems(captions: Sequence[Caption], root: Path, project: Path) -> list[str]:
    """List every name without a picture, with the first caption that needs it."""
    numbers = _named(captions)
    files = find(root, project) if numbers else {}
    folders = f"{(project / FOLDER).as_posix()} or in {SHARED_FOLDER.as_posix()}"
    return [
        f"caption {number}: no picture for :{name}:, put {', '.join(name + kind for kind in TYPES[:-1])} "
        f"or {name}{TYPES[-1]} in {folders}"
        for name, number in numbers.items()
        if name not in files
    ]
