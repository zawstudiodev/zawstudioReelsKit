from __future__ import annotations

from pathlib import Path

from reelskit.delivery import settings
from reelskit.motion import lint


def page_findings(project_dir: Path) -> list[str] | None:
    """Return the unsafe code in the folder of the film page, or None when the project renders no page."""
    path = settings.engine_file(project_dir)
    if path is None or path.name != "motion.json":
        return None
    page = settings.read_json(path).get("page")
    if not isinstance(page, str) or not (Path.cwd() / page).is_file():
        return None
    return lint.findings((Path.cwd() / page).parent, Path.cwd())
