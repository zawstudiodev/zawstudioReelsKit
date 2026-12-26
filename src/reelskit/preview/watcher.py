from __future__ import annotations

from collections.abc import Iterator
from contextlib import suppress
from pathlib import Path

from reelskit.delivery.freshness import inputs
from reelskit.project.timeline import finished_film
from reelskit.project.workspace import THEME


class Watcher:
    """Finds the files of a film that somebody changed, added or removed.

    It compares dates and sizes, so it needs no package and works the same way on every system and on a network drive.
    """

    def __init__(self, project: Path, root: Path) -> None:
        self._project = project
        self._root = root
        self._seen = dict(self._look())

    def _look(self) -> Iterator[tuple[Path, tuple[int, int]]]:
        for path in (*inputs(self._project, self._root), self._root / THEME, finished_film(self._project)):
            with suppress(OSError):
                file = path.stat()
                yield path, (file.st_mtime_ns, file.st_size)

    def changes(self) -> set[Path]:
        """Return what changed since the last call."""
        before, self._seen = self._seen, dict(self._look())
        return {path for path, _ in before.items() ^ self._seen.items()}
