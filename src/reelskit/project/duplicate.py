"""Starts a new project from the sources of another one, and gives a project another name."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

from reelskit.delivery.freshness import project_files
from reelskit.project.overview import is_project
from reelskit.project.scaffold import FOLDERS, new_folder, path_from_run_folder
from reelskit.project.status import FILE_NAME as STATUS_FILE
from reelskit.project.used_assets import CODE_TYPES

REWRITTEN = ("data", "film")
_SLUG_FIELD = re.compile(rb'("slug"\s*:\s*)"(?:[^"\\]|\\.)*"')


def _moved(content: bytes, old: str, new: str) -> bytes:
    """Point the paths that start with the old project to the new one, and leave every other byte as it is."""
    path = re.compile(rb"(?<![\w.-])" + re.escape(f"{old}/".encode()))
    return path.sub(lambda _: f"{new}/".encode(), content)


def _repointed(file: Path, relative: Path, old: str, new: str, slug: str) -> bytes | None:
    """Return the new content of a file that names its project, or None when nothing changes."""
    if relative.parts[0] not in REWRITTEN or file.suffix.lower() not in CODE_TYPES:
        return None
    content = file.read_bytes()
    changed = _moved(content, old, new)
    if relative.as_posix() == "data/reel.json":
        changed = _SLUG_FIELD.sub(lambda match: match[1] + f'"{slug}"'.encode(), changed, count=1)
    return changed if changed != content else None


def rename_project(source: Path, slug: str) -> Path:
    """Rename the folder of a project and the paths in ``data`` and ``film`` that point to it.

    Results keep their names, because a film that was made keeps the name it may be shared under.
    """
    if not is_project(source):
        raise FileNotFoundError(f"no such project: {source}")
    source = Path(os.path.abspath(source))
    if Path.cwd().is_relative_to(source):
        raise ValueError("run this command from outside the project that it renames")
    target = new_folder(source.parent, slug)
    old, new = path_from_run_folder(source), path_from_run_folder(target)
    changes = {}
    for file in project_files(source):
        relative = file.relative_to(source)
        if (content := _repointed(file, relative, old, new, slug)) is not None:
            changes[relative] = content
    source.rename(target)
    for relative, content in changes.items():
        (target / relative).write_bytes(content)
    return target


def copy_project(source: Path, projects_root: Path, slug: str) -> Path:
    """Copy a project without its results and return the new folder.

    Hidden files and files that programs create again are left out too. A failed copy leaves no folder.
    """
    if not is_project(source):
        raise FileNotFoundError(f"no such project: {source}")
    target = new_folder(projects_root, slug)
    if Path(os.path.abspath(target)).is_relative_to(os.path.abspath(source)):
        raise ValueError(f"{target} is inside {source}, choose another --projects-root")
    # The status says what the owner accepted, so a new film starts without one.
    files = [file for file in project_files(source) if file != source / STATUS_FILE]
    old, new = path_from_run_folder(source), path_from_run_folder(target)
    target.mkdir(parents=True)
    try:
        for folder in FOLDERS:
            (target / folder).mkdir()
        for file in files:
            relative = file.relative_to(source)
            copy = target / relative
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, copy)
            if (content := _repointed(copy, relative, old, new, slug)) is not None:
                copy.write_bytes(content)
    except BaseException:
        shutil.rmtree(target, ignore_errors=True)
        raise
    return target
