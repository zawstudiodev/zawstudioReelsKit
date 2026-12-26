"""A folder for films, for people who installed the package and have no clone of the kit."""

from __future__ import annotations

import contextlib
from pathlib import Path

from reelskit.project import workspace
from reelskit.project.scaffold import scaffold

FIRST_PROJECT = "first-film"


def projects(folder: Path) -> list[str]:
    root = folder / workspace.PROJECTS
    return sorted(path.name for path in root.iterdir() if path.is_dir()) if root.is_dir() else []


def set_up(folder: Path) -> Path | None:
    """Create the ``work`` folder and, when it has no project yet, the first one. Return the path of a new project.

    The path starts in ``folder``, because reels finds the pages of its films only from there.
    """
    folder.mkdir(parents=True, exist_ok=True)
    with contextlib.chdir(folder):
        workspace.prepare(Path())
        return None if projects(Path()) else scaffold(workspace.PROJECTS, FIRST_PROJECT)
