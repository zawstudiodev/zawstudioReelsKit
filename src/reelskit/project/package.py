"""The list in a package from ``reels pack`` and the rules for the paths that a package may hold."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from ntpath import isreserved
from typing import IO

from reelskit.project.workspace import ASSETS, PROJECTS

VERSION = 1
PLACES = (f"{ASSETS.as_posix()}/", f"{PROJECTS.as_posix()}/")
_BLOCK = 1 << 20


@dataclass(frozen=True, slots=True)
class PackedFile:
    """One file of a package. ``license`` is empty for a file that no asset manifest describes."""

    path: str
    bytes: int
    sha256: str
    license: str = ""


@dataclass(frozen=True, slots=True)
class Index:
    """Content of ``manifest.json`` in a package. All paths start in the folder where ``reels`` runs."""

    version: int
    kit_version: str
    project: str
    files: tuple[PackedFile, ...]
    left_out: tuple[str, ...] = ()


class Summed:
    """Reads a file in blocks and counts its size and SHA-256 on the way."""

    def __init__(self, source: IO[bytes]) -> None:
        self._source = source
        self._digest = hashlib.sha256()
        self.size = 0

    def blocks(self) -> Iterator[bytes]:
        while block := self._source.read(_BLOCK):
            self._digest.update(block)
            self.size += len(block)
            yield block

    @property
    def sha256(self) -> str:
        return self._digest.hexdigest()


def path_problem(path: str) -> str | None:
    """Tell why a package may not hold this path. It must work on every system and stay in the private folders."""
    if not path.startswith(PLACES):
        return f"it is outside of {ASSETS.as_posix()} and {PROJECTS.as_posix()}"
    names = path.split("/")
    if not path.isprintable() or isreserved(path) or not all(name and not name.startswith(".") for name in names):
        return "its name is hidden or not allowed on every system"
    return None


def path_problems(project: str, paths: Iterable[str]) -> list[str]:
    """Return what is wrong with the place of the project and with the paths of its files."""
    if not project.startswith(PLACES[1]) or path_problem(project):
        return [f"{project}: a project must be in {PROJECTS.as_posix()} of the folder where you run the command"]
    problems: list[str] = []
    seen: dict[str, str] = {}
    for path in paths:
        if problem := path_problem(path):
            problems.append(f"{path}: {problem}")
        elif (other := seen.setdefault(path.casefold(), path)) != path:
            problems.append(f"{path}: Windows and macOS cannot keep it next to {other}")
    return problems
