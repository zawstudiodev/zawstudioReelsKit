from __future__ import annotations

import json
import os
import re
import shutil
import unicodedata
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from reelskit.defaults import choose
from reelskit.delivery.profiles import AUTO
from reelskit.project.brief import brief_text, seconds
from reelskit.project.config import default_config
from reelskit.project.json_schema import save_schema
from reelskit.schema import SCHEMA_FIELD, SCHEMA_FOLDER, read_object, schema_name

FOLDERS = ("assets", "data", "film", "out", "video")
PACKED_SAMPLE = Path("project") / "sample"
CLONED_SAMPLE = Path("templates") / "project"
_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def sample_folder() -> Path:
    """Return the sample project. The build packs it next to the code, a clone keeps it in ``templates``."""
    package = Path(__file__).resolve().parents[1]
    packed = package / PACKED_SAMPLE
    return packed if packed.is_dir() else package.parents[1] / CLONED_SAMPLE


def run_folder(project: Path) -> Path:
    """Return the folder to run reels in: the current one, or the parent of a project that lies outside of it.

    The motion engine serves only the folder where it runs. Links are not followed, because it opens files through them.
    """
    path = Path(os.path.abspath(project))
    current = Path.cwd()
    return current if path.is_relative_to(current) else path.parent


def path_from_run_folder(project: Path) -> str:
    return Path(os.path.abspath(project)).relative_to(run_folder(project)).as_posix()


def write_json(path: Path, content: dict[str, Any]) -> None:
    path.write_text(json.dumps(content, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def named_data(path: Path, content: dict[str, Any]) -> dict[str, Any]:
    """Return a data file of a project that names its schema for the editor. A schema that it already names stays.

    The schema lies in the project, because VS Code loads no schema from an address that the user has not trusted.
    """
    local = f"../{SCHEMA_FOLDER}/{schema_name(path.name)}"
    named = {SCHEMA_FIELD: local} | content
    if named[SCHEMA_FIELD] == local:
        save_schema(path.name, path.parent.parent / SCHEMA_FOLDER)
    return named


def write_data(path: Path, content: dict[str, Any]) -> None:
    write_json(path, named_data(path, content))


def new_folder(projects_root: Path, slug: str) -> Path:
    """Return the folder for a new project. A wrong name and a taken one are refused."""
    if not _SLUG.match(slug):
        raise ValueError("a slug may contain only lowercase letters, digits and hyphens, e.g. `summer-in-gdansk`")
    target = projects_root / slug
    if target.exists():
        raise FileExistsError(f"project already exists: {target}")
    return target


def new_project(projects_root: Path, slug: str) -> Path:
    """Create the empty folders of a new project and return its directory."""
    target = new_folder(projects_root, slug)
    for folder in FOLDERS:
        (target / folder).mkdir(parents=True)
    return target


def write_brief(project: Path, slug: str, answers: Mapping[str, str] | None = None) -> None:
    (project / "brief.md").write_text(brief_text(slug, answers or {}), encoding="utf-8")


def slug_from(name: str) -> str:
    """Make a slug from a file or folder name, or nothing when the name has no letters or digits of Latin."""
    plain = unicodedata.normalize("NFKD", name.lower().replace("ł", "l")).encode("ascii", "ignore").decode()
    return "-".join(re.findall(r"[a-z0-9]+", plain))


def scaffold(
    projects_root: Path,
    slug: str,
    content: str = AUTO,
    platform: str | None = None,
    answers: Mapping[str, str] | None = None,
) -> Path:
    """Create a new reel project with a sample film that renders at once, and return its directory.

    The wanted length and the platform of the brief also go to ``reel.json``.
    """
    sample = sample_folder()
    film = read_object(sample / "data" / "motion.json")
    target = new_project(projects_root, slug)
    shutil.copytree(sample / "film", target / "film", dirs_exist_ok=True)
    page = f"{path_from_run_folder(target)}/film/index.html"
    write_data(target / "data" / "motion.json", film | {"page": page})
    config = default_config(slug, content, platform or choose("platform").value) | {"duration_s": film["duration"]}
    if length := (answers or {}).get("length"):
        config["target_seconds"] = seconds(length)
    write_data(target / "data" / "reel.json", config)
    write_brief(target, slug, answers)
    return target
