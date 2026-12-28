"""The catalogue of ready blocks of animated films and the copies of them in a project."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

CATALOGUE = Path(__file__).resolve().parents[1] / "blocks"
SHARED = "base.js"
FOLDER = Path("film") / "blocks"


@dataclass(frozen=True)
class Block:
    name: str
    function: str
    description: str
    settings: dict[str, str]

    @property
    def source(self) -> Path:
        return CATALOGUE / f"{self.name}.js"

    @property
    def preview(self) -> Path:
        return CATALOGUE / "previews" / f"{self.name}.png"


def catalogue() -> tuple[Block, ...]:
    entries = json.loads((CATALOGUE / "catalogue.json").read_text(encoding="utf-8"))
    return tuple(Block(name, **entry) for name, entry in entries.items())


def find(name: str) -> Block:
    known = {block.name: block for block in catalogue()}
    if name not in known:
        raise ValueError(f"there is no block '{name}', use one of: {', '.join(known)}")
    return known[name]


def add(block: Block, project: Path, replace: bool = False) -> list[Path]:
    """Copy the source of a block into the project and return the written files.

    A file that the user changed stays as it is, unless ``replace`` asks for the one of the catalogue.
    """
    if not (project / "film").is_dir():
        raise FileNotFoundError(f"{project} has no film folder, make an animated project with `reels init`")
    target = project / FOLDER
    changed: list[tuple[Path, bytes]] = []
    for source in (block.source, CATALOGUE / SHARED):
        copy, content = target / source.name, source.read_bytes()
        if copy.is_symlink():
            raise ValueError(f"{copy} is a link, delete it first")
        if copy.is_file():
            if copy.read_bytes() == content or (source.name == SHARED and not replace):
                continue
            if not replace:
                raise FileExistsError(f"{copy} was changed, add --replace to overwrite it")
        changed.append((copy, content))
    target.mkdir(exist_ok=True)
    for copy, content in changed:
        copy.write_bytes(content)
    return [copy for copy, _ in changed]
