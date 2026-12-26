"""The catalogue of ready scenes. A project gets a copy of their source, so that its author can change everything."""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from reelskit.motion.spec import MotionSpec
from reelskit.schema import read_object

SOURCE = Path(__file__).parents[1] / "blocks"
FOLDER = "blocks"
SHARED = ("base.css", "base.js")
DETAILS = "block.json"
PREVIEW = "preview.png"
LIBRARY = '"motion"'


def seconds(value: float) -> str:
    return f"{round(value, 3):g}"


@dataclass(frozen=True, slots=True)
class Setting:
    """One value that a scene takes. The sample shows what to write there."""

    name: str
    about: str
    sample: Any


@dataclass(frozen=True, slots=True)
class Block:
    """A ready scene. ``picture_at`` is the moment of its preview in seconds."""

    name: str
    about: str
    length: float
    picture_at: float
    settings: tuple[Setting, ...]

    @property
    def function(self) -> str:
        """Name the function of ``before-after`` as JavaScript does: ``beforeAfter``."""
        first, *others = self.name.split("-")
        return first + "".join(map(str.capitalize, others))

    @property
    def preview(self) -> Path:
        return SOURCE / self.name / PREVIEW

    @property
    def files(self) -> tuple[Path, ...]:
        return tuple(SOURCE / self.name / f"{self.name}{ending}" for ending in (".css", ".js"))


@dataclass(frozen=True, slots=True)
class Scene:
    """Lines for the film script that show one block from one second to another."""

    block: Block
    start: float

    @property
    def end(self) -> float:
        return self.start + self.block.length

    @property
    def import_line(self) -> str:
        return f"import {{ {self.block.function} }} from './{FOLDER}/{self.block.name}.js';"

    @property
    def code(self) -> str:
        times = [f"  from: {seconds(self.start)},", f"  to: {seconds(self.end)},"]
        samples = [
            f"  {setting.name}: {json.dumps(setting.sample, ensure_ascii=False)},"
            for setting in self.block.settings
            if setting.sample != ""
        ]
        return "\n".join((f"{self.block.function}(stage, {{", *times, *samples, "}),"))


def _read(folder: Path) -> Block:
    details = read_object(folder / DETAILS)
    settings = tuple(Setting(name, **value) for name, value in details.pop("settings").items())
    return Block(folder.name, settings=settings, **details)


@cache
def catalogue() -> tuple[Block, ...]:
    return tuple(_read(path.parent) for path in sorted(SOURCE.glob(f"*/{DETAILS}")))


def choose(names: Iterable[str]) -> tuple[Block, ...]:
    """Return the blocks with these names, each once, or all of them without names."""
    known = {block.name: block for block in catalogue()}
    wanted = tuple(dict.fromkeys(names)) or tuple(known)
    for name in wanted:
        if name not in known:
            raise ValueError(f"unknown block '{name}'. Available: {', '.join(known)}")
    return tuple(known[name] for name in wanted)


def scenes(blocks: Iterable[Block], start: float = 0) -> list[Scene]:
    """Put the blocks one after another."""
    found: list[Scene] = []
    for block in blocks:
        found.append(Scene(block, start))
        start = found[-1].end
    return found


def page_folder(project: Path, spec: MotionSpec) -> Path:
    """Return the folder of the film page. The blocks need the animation library under the name ``motion``."""
    page = Path(spec.page)
    if not page.is_file():
        raise FileNotFoundError(f"no such file: {spec.page}, the page of {project} in data/motion.json")
    if LIBRARY not in page.read_text(encoding="utf-8", errors="replace"):
        library = '{ "imports": { "motion": "/@reelskit/motion.js" } }'
        raise ValueError(f"{spec.page} has no import map for the blocks, add one with {library}")
    return page.parent


def copy(blocks: Sequence[Block], folder: Path) -> tuple[list[Path], list[Path]]:
    """Copy the source of the blocks and return the new files, and the changed ones that stay as they are."""
    target = folder / FOLDER
    target.mkdir(exist_ok=True)
    added, kept = [], []
    for source in (*(SOURCE / name for name in SHARED), *(file for block in blocks for file in block.files)):
        file, content = target / source.name, source.read_bytes()
        if not file.exists():
            file.write_bytes(content)
            added.append(file)
        elif file.read_bytes().replace(b"\r\n", b"\n") != content.replace(b"\r\n", b"\n"):
            kept.append(file)
    return added, kept
