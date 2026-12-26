"""Finds focus points, such as a face, that a layout puts under the interface of an app."""

from __future__ import annotations

import shutil
from pathlib import Path

from reelskit.film.clip_guide import covered_points, slot_name
from reelskit.film.clips import read_source
from reelskit.film.guide_files import FOLLOW, ZOOM
from reelskit.film.spec import FilmSpec, PlacedLayout, Scene

CAMERAS = {
    ZOOM: ("the zoom shows its point", "Zoom in more, or show"),
    FOLLOW: ("the subject is", "Show"),
}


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


def _focus_notes(layout: PlacedLayout, slot: int, root: Path, height: int) -> list[str]:
    return [
        f"from {start:g} s on the focus point is at y {y}, under the interface of the app. Correct the focus, or "
        "choose another layout, area or place"
        for start, y in _covered_points(layout, slot, root, height)[:1]
    ]


def _camera_notes(scene: Scene, slot: int, root: Path, fps: int, height: int) -> list[str]:
    clip = scene.clips[slot]
    if clip.fit not in CAMERAS:
        return []
    shown, advice = CAMERAS[clip.fit]
    return [
        f"at {second:g} s {shown} at y {y}, under the interface of the app. {advice} the clip in a layout, for example "
        "window"
        for second, y in covered_points(scene, slot, fps, read_source(root / clip.file).shape, height)[:1]
    ]


def covered_focus(spec: FilmSpec, root: Path) -> list[str]:
    """Name every slot with a ``focus`` or a camera that cannot bring its point out of the covered zones."""
    notes: list[str] = []
    for index, scene in enumerate(spec.scenes):
        layout = scene.layout
        if not isinstance(layout, PlacedLayout) or shutil.which("ffprobe") is None:
            continue
        for slot in range(len(layout.slots)):
            found = _focus_notes(layout, slot, root, spec.size[1])
            found += _camera_notes(scene, slot, root, spec.fps, spec.size[1])
            notes += [f"{slot_name(index, slot, len(layout.slots))}: {note}" for note in found]
    return notes
