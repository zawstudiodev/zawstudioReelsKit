"""Starting points of new projects: the built-in templates and folders of the user."""

from __future__ import annotations

import shutil
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from reelskit.defaults import choose
from reelskit.delivery.profiles import AUTO
from reelskit.project import blocks, scaffold
from reelskit.project.brief import seconds
from reelskit.project.config import default_config
from reelskit.schema import read_object

FOLDER = Path(__file__).resolve().parents[1] / "templates"
MANIFEST = "template.json"
_COPIED = ("film", "data", "assets", "brief.md")


@dataclass(frozen=True)
class Template:
    name: str
    description: str
    blocks: tuple[str, ...]


def built_in() -> tuple[Template, ...]:
    found = []
    for path in sorted(FOLDER.glob(f"*/{MANIFEST}")):
        entry = read_object(path)
        found.append(Template(path.parent.name, entry["description"], tuple(entry["blocks"])))
    return tuple(found)


def _source(name: str) -> tuple[Path, Template | None]:
    for template in built_in():
        if template.name == name:
            return FOLDER / name, template
    folder = Path(name)
    if not folder.is_dir():
        names = ", ".join(template.name for template in built_in())
        raise ValueError(f"there is no template '{name}', use one of: {names}, or the path of a folder")
    missing = [part for part in ("film/index.html", "data/motion.json") if not (folder / part).is_file()]
    if missing:
        raise ValueError(f"{folder} cannot be a template, it has no {' and no '.join(missing)}")
    return folder, None


def _config(source: Path, slug: str, content: str, platform: str | None, duration: float) -> dict[str, Any]:
    """Keep the settings of a template folder. The name of the project and the options of the command win."""
    own = source / "data" / "reel.json"
    config = default_config(slug, content, platform or choose("platform").value)
    if own.is_file():
        given = {"content": content} if content != AUTO else {}
        given |= {"platform": platform} if platform else {}
        config = config | read_object(own) | given
    return config | {"slug": slug, "duration_s": duration}


def require(name: str) -> None:
    """Refuse a template that is not there, before anything is asked or written."""
    _source(name)


def _write_brief(project: Path, slug: str, answers: Mapping[str, str] | None) -> None:
    """Keep the notes of the template under the answers of the user, or alone when nothing was asked."""
    path = project / "brief.md"
    if not path.is_file():
        scaffold.write_brief(project, slug, answers)
    elif answers:
        notes = path.read_text(encoding="utf-8-sig")
        if notes.startswith("# "):
            notes = notes.partition("\n")[2]
        scaffold.write_brief(project, slug, answers)
        with path.open("a", encoding="utf-8") as brief:
            below = f"\n{notes.strip()}".replace("\n## ", "\n### ")
            brief.write(f"\n## From the template\n{below}\n")


def create(
    projects_root: Path,
    slug: str,
    name: str,
    content: str = AUTO,
    platform: str | None = None,
    answers: Mapping[str, str] | None = None,
) -> Path:
    """Create a project from a template and return its folder.

    The wanted length and the platform of the brief also go to ``reel.json``.
    """
    source, template = _source(name)
    film = read_object(source / "data" / "motion.json")
    if template is None and source.resolve() in (projects_root / slug).resolve().parents:
        raise ValueError(f"the new project cannot lie inside its template {source}")
    if template is None:
        if any(path.is_symlink() for path in source.rglob("*")):
            raise ValueError(f"the template {source} has a link, put the files themselves there")
        if (source / "brief.md").is_file():
            (source / "brief.md").read_text(encoding="utf-8-sig")
    target = scaffold.new_project(projects_root, slug)
    if template is not None:
        shutil.copytree(scaffold.sample_folder() / "film", target / "film", dirs_exist_ok=True)
    for part in _COPIED:
        if (source / part).is_dir():
            shutil.copytree(source / part, target / part, dirs_exist_ok=True)
        elif (source / part).is_file():
            shutil.copy2(source / part, target / part)
    for block in template.blocks if template else ():
        blocks.add(blocks.find(block), target)
    page = f"{scaffold.path_from_run_folder(target)}/film/index.html"
    scaffold.write_data(target / "data" / "motion.json", film | {"page": page})
    config = _config(source, slug, content, platform, film["duration"])
    if length := (answers or {}).get("length"):
        config["target_seconds"] = seconds(length)
    scaffold.write_data(target / "data" / "reel.json", config)
    _write_brief(target, slug, answers)
    return target
