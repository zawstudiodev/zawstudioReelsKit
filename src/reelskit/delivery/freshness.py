"""Tells whether a finished film still shows the current project."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from reelskit.schema import read_object

RESULTS = "out"


def _texts(value: object) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _texts(item)
    elif isinstance(value, list):
        for item in value:
            yield from _texts(item)


def _inputs(project: Path, engine: Path, root: Path) -> Iterator[Path]:
    """Files in the folders of the project, and files elsewhere that the engine file names, such as a shared font."""
    for folder in project.iterdir():
        if folder.is_dir() and folder.name != RESULTS and not folder.name.startswith("."):
            yield from (path for path in folder.rglob("*") if path.is_file() and not path.name.startswith("."))
    yield from (root / text for text in _texts(read_object(engine)) if (root / text).is_file())


def changed_input(project: Path, engine: Path, film: Path, root: Path) -> Path | None:
    """Return the newest file that changed after the film was rendered, or None when the film is up to date."""
    newest = max(_inputs(project, engine, root), key=lambda path: path.stat().st_mtime_ns)
    return newest if newest.stat().st_mtime_ns > film.stat().st_mtime_ns else None
