"""Finds focus points, such as a face, that a layout puts under the interface of an app."""

from __future__ import annotations

import shutil
from pathlib import Path

from reelskit.film.clips import read_source
from reelskit.film.spec import FilmSpec, PlacedLayout


def _covered_points(layout: PlacedLayout, slot: int, root: Path, height: int) -> list[tuple[float, int]]:
    """Return the times from which the focus point of a slot is covered, and its height in the frame then."""
    clip, free = layout.slots[slot], range(layout.zones.top, height - layout.zones.bottom + 1)
    if clip.focus is None:
        return []
    shape = read_source(root / clip.file).shape
    shown = [(stage.start, stage.windows[slot]) for stage in layout.stages if stage.windows[slot].y < height]
    if clip.fit == "contain":
        shown = [(start, window.fitted(shape)) for start, window in shown]
    points = [(start, window.focus_height(shape, clip.focus[1])) for start, window in shown]
    return [(start, y) for start, y in points if y not in free]


def covered_focus(spec: FilmSpec, root: Path) -> list[str]:
    """Name every slot with a ``focus`` that the layout cannot bring out of the covered zones."""
    layouts = {index: scene.layout for index, scene in enumerate(spec.scenes, start=1)}
    notes: list[str] = []
    for index, layout in layouts.items():
        if not isinstance(layout, PlacedLayout) or shutil.which("ffprobe") is None:
            continue
        for slot in range(len(layout.slots)):
            if points := _covered_points(layout, slot, root, spec.size[1]):
                start, y = points[0]
                notes.append(
                    f"scene {index}, slot {slot + 1}: from {start:g} s on the focus point is at y {y}, under the "
                    "interface of the app. Correct the focus, or choose another layout, area or place"
                )
    return notes
