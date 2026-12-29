"""A slideshow from a folder of pictures: one scene for each picture, in the order of the file names."""

from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from reelskit.delivery.profiles import AUTO
from reelskit.project import assets
from reelskit.project.config import default_config
from reelskit.project.scaffold import new_project, path_from_run_folder, run_folder, write_brief, write_data
from reelskit.project.workspace import ASSETS
from reelskit.standards import MAX_DURATION_S, SLIDE_S

PAGE = Path(__file__).parent / "slideshow"
SHOWN = frozenset({".avif", ".jpeg", ".jpg", ".png", ".svg", ".webp"})
CONTENT = "slideshow"


@dataclass(frozen=True, slots=True)
class Slideshow:
    """What was made: the project, the copies of the pictures and the names of the files that were left out."""

    project: Path
    pictures: tuple[Path, ...]
    left_out: tuple[str, ...]
    duration: float


def _order(path: Path) -> tuple[list[tuple[int, str]], str]:
    """Sort names as people read them, so ``2.jpg`` comes before ``10.jpg``."""
    pieces = re.split(r"(\d+)", path.name.casefold())
    return [(int(piece), "") if piece.isdecimal() else (-1, piece) for piece in pieces], path.name


def _pictures(folder: Path) -> tuple[list[Path], list[str]]:
    if not folder.is_dir():
        raise FileNotFoundError(f"no folder with pictures: {folder}, check the path")
    files = sorted((path for path in folder.iterdir() if path.is_file() and path.name[0] != "."), key=_order)
    shown = [path for path in files if path.suffix.lower() in SHOWN]
    if not shown:
        raise ValueError(f"there are no pictures in {folder}, use JPG, PNG, WebP, AVIF or SVG files")
    if len(shown) * SLIDE_S > MAX_DURATION_S:
        length = f"{len(shown)} pictures give a film of {len(shown) * SLIDE_S:g} s"
        limit = f"a film takes at most {MAX_DURATION_S} s, leave at most {int(MAX_DURATION_S // SLIDE_S)}"
        raise ValueError(f"{length} and {limit}")
    others = [path.name for path in files if path not in shown and path.suffix.lower() in (".gif", ".heic", ".heif")]
    return shown, others


def _write_page(project: Path, addresses: list[str]) -> float:
    """Write the film page. ``scenes.js`` holds the pictures and their times, so a person can change them."""
    shutil.copytree(PAGE, project / "film", dirs_exist_ok=True)
    scenes = [
        {"picture": address, "from": number * SLIDE_S, "to": (number + 1) * SLIDE_S}
        for number, address in enumerate(addresses)
    ]
    rows = "".join(f"  {json.dumps(scene)},\n" for scene in scenes)
    (project / "film" / "scenes.js").write_text(f"export const pictures = [\n{rows}];\n", encoding="utf-8")
    return len(scenes) * SLIDE_S


def from_photos(folder: Path, projects_root: Path, slug: str, content: str = AUTO, platform: str = "all") -> Slideshow:
    """Copy the pictures to the shared assets, note them without a license and create a film that shows them."""
    shown, left_out = _pictures(folder)
    shared = run_folder(projects_root / slug) / ASSETS
    photos = shared / "photos" / slug
    if photos.exists():
        raise FileExistsError(f"the folder {photos} already exists, choose another name for the project")
    assets.load_manifest(shared)
    project = new_project(projects_root, slug)
    photos.mkdir(parents=True)
    copies = tuple(Path(shutil.copyfile(path, photos / path.name)) for path in shown)
    assets.note_files(shared, "photo", copies)
    base = run_folder(project)
    addresses = [f"/{quote(Path(path).resolve().relative_to(base.resolve()).as_posix())}" for path in copies]
    duration = _write_page(project, addresses)
    motion = {"page": f"{path_from_run_folder(project)}/film/index.html", "duration": duration, "samples": 1}
    write_data(project / "data" / "motion.json", motion)
    kind = CONTENT if content == AUTO else content
    write_data(project / "data" / "reel.json", default_config(slug, kind, platform) | {"duration_s": duration})
    write_brief(project, slug)
    return Slideshow(project, copies, tuple(left_out), duration)
