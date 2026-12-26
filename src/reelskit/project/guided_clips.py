"""Finds the clips whose camera needs points, and writes the points of every clip into the file of its fit."""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from reelskit.delivery.output import replacing
from reelskit.film.clip_layout import Window
from reelskit.film.guide_files import GUIDED_FITS, Guide
from reelskit.film.screen_zoom import Mark
from reelskit.film.spec import FilmSpec, PlacedLayout


@dataclass(frozen=True, slots=True)
class Use:
    """A slot that shows a clip, with its windows and the seconds of the video that it plays."""

    windows: tuple[Window, ...]
    start: float
    end: float


def path_of(project_dir: Path, fit: str) -> Path:
    return project_dir / "data" / GUIDED_FITS[fit]


def uses(spec: FilmSpec, fit: str) -> dict[str, list[Use]]:
    """Return every place in which the film shows each clip with this fit."""
    found: dict[str, list[Use]] = {}
    for scene in spec.scenes:
        if not isinstance(scene.layout, PlacedLayout):
            continue
        for slot, clip in enumerate(scene.layout.slots):
            if clip.fit == fit:
                name = next((name for name in found if Path(name) == Path(clip.file)), clip.file)
                windows = tuple(stage.windows[slot] for stage in scene.layout.stages)
                use = Use(windows, clip.from_s, clip.from_s + scene.end - scene.start)
                found.setdefault(name, []).append(use)
    return found


def _row(mark: Mark) -> str:
    """Write a point in one line. A field that is false says nothing."""
    return json.dumps({key: value for key, value in asdict(mark).items() if value is not False})


def _list(name: str, items: Sequence[object]) -> str:
    """Write one point in each line, so that a person can correct it."""
    rows = ",\n".join(f"        {_row(item)}" for item in items if isinstance(item, Mark))
    return f'      "{name}": [\n{rows}\n      ]' if rows else f'      "{name}": {json.dumps(items)}'


def _entry(entry: Guide) -> str:
    file = json.dumps(entry.file, ensure_ascii=False)
    lists = [_list(item.name, getattr(entry, item.name)) for item in fields(entry) if item.name != "file"]
    return f'    {{\n      "file": {file},\n{",\n".join(lists)}\n    }}'


def save(path: Path, old: Iterable[Guide], new: Iterable[Guide]) -> None:
    """Write the new entries. The old ones of other clips stay."""
    entries = list(new)
    names = {Path(entry.file) for entry in entries}
    kept = [entry for entry in old if Path(entry.file) not in names]
    text = ",\n".join(map(_entry, [*kept, *entries]))
    with replacing(path) as unfinished:
        unfinished.write_text(f'{{\n  "clips": [\n{text}\n  ]\n}}\n', encoding="utf-8")
