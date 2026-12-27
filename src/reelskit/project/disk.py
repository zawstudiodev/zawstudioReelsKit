"""What files and folders take on the disk."""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from reelskit.work_folder import is_link


@dataclass(frozen=True, slots=True)
class Item:
    """A file or a whole folder. ``changed_at`` is the last change of anything in it."""

    path: Path
    bytes: int
    changed_at: datetime


def tree(top: Path) -> Iterator[tuple[Path, list[str], list[str]]]:
    """Walk through a folder without its links. ``os.walk`` follows junctions of Windows, and one can be a circle."""
    for name, folders, files in os.walk(top):
        here = Path(name)
        folders[:] = [folder for folder in folders if not is_link(here / folder)]
        yield here, folders, files


class Scale:
    """Adds up sizes. A saved version is often a second name of the film, and both together take the space of one."""

    def __init__(self) -> None:
        self._counted: set[tuple[int, int]] = set()

    def _size(self, info: os.stat_result) -> int:
        name = info.st_dev, info.st_ino
        if info.st_nlink > 1 and name in self._counted:
            return 0
        self._counted.add(name)
        return info.st_size

    def weigh(self, path: Path) -> Item:
        """Measure a file or a folder. What a running command deletes meanwhile, or nobody may read, is left out."""
        size, newest = 0, 0.0
        inside = (folder / name for folder, _, names in tree(path) for name in names)
        for file in (path, *inside):
            with suppress(OSError):
                info = file.lstat()
                newest = max(newest, info.st_mtime)
                size += 0 if file.is_dir() else self._size(info)
        return Item(path, size, datetime.fromtimestamp(newest, UTC))
