"""Remembers what the films of a table were made from, so that a second run renders only the ones that changed."""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Iterable, Mapping
from contextlib import suppress
from dataclasses import asdict, dataclass
from functools import cache
from pathlib import Path
from uuid import uuid4

from reelskit.delivery.output import replacing
from reelskit.project.assets import sha256_file
from reelskit.schema import SpecError, build, read_object

RECORD = "films.json"


@dataclass(frozen=True, slots=True)
class Finished:
    """One finished film. ``made_from`` is a sum of everything that decides how it looks and sounds."""

    made_from: str
    sha256: str
    length_s: float | None
    passed: bool


def load(folder: Path) -> dict[str, Finished]:
    """Return the finished films by file name. A damaged record counts as none, so its films are rendered again."""
    file = folder / RECORD
    with suppress(OSError, SpecError):
        return {name: build(Finished, film, file.name) for name, film in read_object(file).items()}
    return {}


def save(folder: Path, films: Mapping[str, Finished]) -> None:
    content = {name: asdict(film) for name, film in films.items()}
    with replacing(folder / RECORD) as file:
        file.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


@cache
def _sum(path: Path, size: int, changed_ns: int) -> str:
    return sha256_file(path)


def _current_sum(path: Path) -> str:
    """Read a file only once while its size and date stay the same.

    A file that cannot be read gets another sum every time, because nobody knows whether it changed.
    """
    try:
        state = path.stat()
        return _sum(path, state.st_size, state.st_mtime_ns)
    except OSError:
        return uuid4().hex


def sums(files: Iterable[Path], root: Path) -> dict[str, str]:
    """Return the sum of every file by its path from the run folder, so the whole folder can move."""
    home = Path(os.path.abspath(root))
    paths = {Path(os.path.abspath(file)) for file in files}
    names = {path: path.relative_to(home) if path.is_relative_to(home) else path for path in paths}
    return {name.as_posix(): _current_sum(path) for path, name in names.items()}


def made_from(*facts: object) -> str:
    return hashlib.sha256(json.dumps(facts, sort_keys=True).encode()).hexdigest()


def is_current(film: Path, record: Finished | None, sources: str) -> bool:
    """Tell whether a film exists as it was rendered and would be the same after another render."""
    if record is None or record.made_from != sources:
        return False
    with suppress(OSError):
        return sha256_file(film) == record.sha256
    return False
