from __future__ import annotations

import json
import re
from pathlib import Path
from typing import NamedTuple

from reelskit.agents.skills import SKILLS_DIR, read_skills
from reelskit.packaged import FILES
from reelskit.project.assets import safe_relative_path
from reelskit.schema import SpecError

RECORD_NAME = ".reels-sync.json"
TARGETS: dict[str, Path | None] = {
    "codex": None,
    "claude-code": Path(".claude") / "skills",
}
KIT_FILE = re.compile(r"`(?=(?:docs|examples|src|templates|tests|\.github)/)([^`\s]+)`")


class SyncResult(NamedTuple):
    copied: list[Path]
    removed: list[Path]


def _files(folder: Path) -> set[str]:
    return {path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file()}


def _read_record(target: Path) -> set[str]:
    """Return the files written by the previous sync, relative to the agent folder."""
    path = target / RECORD_NAME
    if not path.is_file():
        return set()
    try:
        return {str(safe_relative_path(name)) for name in json.loads(path.read_text(encoding="utf-8"))["files"]}
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise ValueError(f"{path} is damaged, delete it and sync again: {error}") from None


def _content(path: Path, in_clone: bool) -> bytes:
    """Read a file of a skill. Outside a clone the files of the kit that it names get their address on GitHub."""
    content = path.read_bytes()
    if in_clone or path.suffix != ".md":
        return content
    return KIT_FILE.sub(rf"`{FILES}/\1`", content.decode("utf-8")).encode("utf-8")


def _remove(target: Path, name: str) -> None:
    """Delete one file and the folders that it leaves empty."""
    path = target / name
    path.unlink(missing_ok=True)
    for folder in path.parents:
        if folder == target or (folder.is_dir() and any(folder.iterdir())):
            return
        if folder.is_dir():
            folder.rmdir()


def sync(agent: str, root: Path, source: Path | None = None) -> SyncResult:
    """Make the folder of the agent in ``root`` match the skills, and leave files that a sync did not create alone.

    ``source`` is the folder of the skills, ``.agents/skills`` of a clone by default. An agent that reads this folder
    directly needs no copy there.
    """
    if agent not in TARGETS:
        raise ValueError(f"unknown agent '{agent}'. Available: {', '.join(sorted(TARGETS))}")
    source = source or root / SKILLS_DIR
    target = root / (TARGETS[agent] or SKILLS_DIR)
    if target == source:
        return SyncResult([], [])
    skills, problems = read_skills(source)
    if problems:
        raise SpecError([f"skills have problems: {problems[0]}", *problems[1:]])
    in_clone = source == root / SKILLS_DIR
    previous = _read_record(target)
    sources = {
        f"{skill.name}/{name}": _content(skill.path.parent / name, in_clone)
        for skill in skills
        for name in _files(skill.path.parent)
    }
    owned = {name.split("/", 1)[0] for name in previous}
    for skill in skills:
        own = target / skill.name / skill.path.name
        same = own.is_file() and own.read_bytes() == sources[f"{skill.name}/{own.name}"]
        if skill.name not in owned and own.parent.exists() and not same:
            raise ValueError(f"{own.parent} was not created by a sync, rename or remove it first")

    for name, content in sources.items():
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        (target / name).write_bytes(content)
    for name in sorted(previous - set(sources)):
        _remove(target, name)
    target.mkdir(parents=True, exist_ok=True)
    (target / RECORD_NAME).write_text(json.dumps({"files": sorted(sources)}, indent=2) + "\n", encoding="utf-8")
    names = {skill.name for skill in skills}
    return SyncResult([target / skill.name for skill in skills], [target / name for name in sorted(owned - names)])
