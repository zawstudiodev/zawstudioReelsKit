"""Names the folder and the files that hold the results of a project."""

from __future__ import annotations

import os
from pathlib import Path

from reelskit.defaults import choose
from reelskit.delivery.freshness import RESULTS


def project_name(project: Path) -> str:
    """Name a project after its folder, also when the path is ``.`` or ends with ``..``."""
    return os.path.basename(os.path.abspath(project))


def results_folder(project: Path) -> Path:
    """Return ``out`` in the project, or a folder with its name when ``reels.toml`` sets ``output``.

    Results between the sources of a project would count as its files, and every film would look outdated.
    """
    output = choose("output")
    if output.value is None:
        return project / RESULTS
    folder: Path = output.value / project_name(project)
    if Path(os.path.abspath(folder)).is_relative_to(os.path.abspath(project)):
        place = output.source.removeprefix("set in ")
        raise ValueError(f"{place}: output puts the results of {project} between its own files, choose another folder")
    return folder


def finished_film(project: Path) -> Path:
    return results_folder(project) / f"{project_name(project)}.mp4"
