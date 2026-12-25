"""Names the folder and the files that hold the results of a project."""

from __future__ import annotations

import os
from pathlib import Path

from reelskit.delivery.freshness import RESULTS


def project_name(project: Path) -> str:
    """Name a project after its folder, also when the path is ``.`` or ends with ``..``."""
    return os.path.basename(os.path.abspath(project))


def results_folder(project: Path) -> Path:
    return project / RESULTS


def finished_film(project: Path) -> Path:
    return results_folder(project) / f"{project_name(project)}.mp4"
