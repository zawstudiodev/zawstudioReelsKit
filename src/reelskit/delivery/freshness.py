"""Tells whether a finished film still shows the current project."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote

from reelskit.schema import read_object

RESULTS = "out"
HIDDEN = (".", "~$")
CREATED_BY_PROGRAMS = frozenset({"__pycache__", "desktop.ini", "thumbs.db"})
CODE = frozenset({".css", ".htm", ".html", ".js", ".json", ".mjs", ".py", ".svg"})
PACKAGES = "node_modules"
RENAMED_WITHIN_NS = 60 * 10**9


def _texts(value: object) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _texts(item)
    elif isinstance(value, list):
        for item in value:
            yield from _texts(item)


def _is_ignored(name: str) -> bool:
    return name.startswith(HIDDEN) or name.lower() in CREATED_BY_PROGRAMS


def _project_files(project: Path) -> Iterator[Path]:
    """Yield the files of the project without its results, hidden files and files that programs create again."""
    for entry in project.iterdir():
        if entry.name != RESULTS and not _is_ignored(entry.name):
            for path in (entry, *entry.rglob("*")):
                if path.is_file() and not any(map(_is_ignored, path.relative_to(entry).parts)):
                    yield path


def _is_named(path: Path, text: str) -> bool:
    return path.name in text or quote(path.name) in text


def _inputs(project: Path, engine: Path, root: Path) -> Iterator[Path]:
    """Files that the film can show: all in the folders of the project, and files elsewhere that the engine file names.

    Next to the folders there are also notes and results, so there only code counts, and files that the code names.
    """
    files = list(_project_files(project))
    code = {path for path in files if path.suffix.lower() in CODE}
    text = "\n".join(path.read_text(encoding="utf-8", errors="replace") for path in code if PACKAGES not in path.parts)
    yield from (path for path in files if path.parent != project or path in code or _is_named(path, text))
    yield from (root / text for text in _texts(read_object(engine)) if (root / text).is_file())


def changed_input(project: Path, engine: Path, film: Path, root: Path) -> Path | None:
    """Return the newest file that changed after the film was rendered, or None when the film is up to date.

    A file that replaces another one can bring an older date along. So the moment counts too when it came to its place,
    which Windows stores as the creation. It says nothing when the film was copied with its project after the render.
    """
    rendered = film.stat()
    copied = rendered.st_ctime_ns - rendered.st_mtime_ns > RENAMED_WITHIN_NS
    changes: dict[Path, int] = {}
    for path in _inputs(project, engine, root):
        times = path.stat()
        changes[path] = times.st_mtime_ns if copied else max(times.st_mtime_ns, times.st_ctime_ns)
    newest = max(changes, key=changes.__getitem__)
    return newest if changes[newest] > rendered.st_mtime_ns else None
