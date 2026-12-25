"""Turns the clicks of screen recordings into focus points for the camera and keeps them in ``data/zoom.json``."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import asdict, replace
from math import ceil
from pathlib import Path

from reelskit.delivery.output import replacing
from reelskit.film import screen_zoom
from reelskit.film.clip_camera import Aim, filling, visible
from reelskit.film.clip_layout import Window
from reelskit.film.clip_pointer import SCREEN_LINES
from reelskit.film.screen_zoom import Mark, Point, Recording, ZoomFile
from reelskit.film.spec import FilmSpec, PlacedLayout
from reelskit.project.click_log import ClickLog
from reelskit.standards import MIN_READABLE_TEXT, SCREEN_TEXT_SIZE

LEAD_S = 0.3
MIN_STAY_S = 0.5
CALM_SHARE = 0.8
WIDEST, CLOSEST = 1.0, 3.0
CURSOR_TOLERANCE = 0.003
DIGITS = 4


def path_of(project_dir: Path) -> Path:
    return project_dir / "data" / screen_zoom.FILE_NAME


def zoomed_clips(spec: FilmSpec) -> dict[str, list[Window]]:
    """Return every place in which the film shows each clip with the fit ``zoom``."""
    found: dict[str, list[Window]] = {}
    for scene in spec.scenes:
        if not isinstance(scene.layout, PlacedLayout):
            continue
        for slot, clip in enumerate(scene.layout.slots):
            if clip.fit == "zoom":
                found.setdefault(clip.file, []).extend(stage.windows[slot] for stage in scene.layout.stages)
    return found


def readable_zoom(windows: Sequence[Window], shape: float) -> float:
    """Return the zoom at which usual text of a screen is as large as text of a film must be, in tenths."""
    height = min(max(window.h, window.w / shape) for window in windows)
    needed = MIN_READABLE_TEXT * SCREEN_LINES / (SCREEN_TEXT_SIZE * height)
    return min(max(ceil(needed * 10) / 10, WIDEST), CLOSEST)


def _is_well_inside(place: float, start: float, length: float, next_start: float) -> bool:
    """Check that a place is well inside of the view, or that no move could bring it further from the edge."""
    edge = length * (1 - CALM_SHARE) / 2
    return start + edge <= place <= start + length - edge or round(next_start - start, DIGITS) == 0


def _is_in_view(aim: Aim, click: Aim, window: Window, shape: float) -> bool:
    left, top, size = visible(aim, window, shape)
    next_left, next_top, _ = visible(click, window, shape)
    wide, high = filling(window, shape)
    pairs = ((click.x, left, wide * size, next_left), (click.y, top, high * size, next_top))
    return all(_is_well_inside(*pair) for pair in pairs)


def points(clicks: Sequence[Mark], windows: Sequence[Window], shape: float, zoom: float) -> tuple[Point, ...]:
    """Return a point a moment before each click that the camera does not show well where it stands."""
    found: list[Point] = []
    aim: Aim | None = None
    for click in clicks:
        wanted = Aim(click.x, click.y, zoom)
        if aim is not None and all(_is_in_view(aim, wanted, window, shape) for window in windows):
            continue
        earliest = found[-1].time + MIN_STAY_S if found else 0
        time = round(max(click.time - LEAD_S, earliest), 3)
        found.append(Point(time=time, x=round(click.x, DIGITS), y=round(click.y, DIGITS), zoom=zoom))
        aim = wanted
    return tuple(found)


def _distance(mark: Mark, first: Mark, last: Mark) -> float:
    """Return how far a mark is from the even way between two others."""
    share = (mark.time - first.time) / (last.time - first.time)
    x, y = first.x + share * (last.x - first.x), first.y + share * (last.y - first.y)
    return max(abs(mark.x - x), abs(mark.y - y))


def _simplified(marks: Sequence[Mark]) -> tuple[Mark, ...]:
    """Keep only the marks that change the way of the cursor, with the method of Ramer, Douglas and Peucker."""
    kept = {0, len(marks) - 1} if marks else set()
    open_parts = [(0, len(marks) - 1)]
    while open_parts:
        first, last = open_parts.pop()
        inner = range(first + 1, last)
        if not inner:
            continue
        farthest = max(inner, key=lambda index: _distance(marks[index], marks[first], marks[last]))
        if _distance(marks[farthest], marks[first], marks[last]) > CURSOR_TOLERANCE:
            kept.add(farthest)
            open_parts += [(first, farthest), (farthest, last)]
    return tuple(
        replace(marks[index], x=round(marks[index].x, DIGITS), y=round(marks[index].y, DIGITS))
        for index in sorted(kept)
    )


def recording(
    file: str, log: ClickLog, windows: Sequence[Window], shape: float, duration: float, zoom: float | None
) -> Recording:
    """Make the entry of one clip. Marks after the end of the video are left out."""
    clicks, cursor = ([mark for mark in marks if mark.time <= duration] for marks in (log.clicks, log.cursor))
    chosen = points(clicks, windows, shape, zoom or readable_zoom(windows, shape))
    rounded = tuple(replace(click, x=round(click.x, DIGITS), y=round(click.y, DIGITS)) for click in clicks)
    return Recording(file=file, points=chosen, clicks=rounded, cursor=_simplified(cursor))


def _lines(name: str, marks: Sequence[Mark]) -> str:
    """Write one mark in each line, so that a person can correct it."""
    rows = ",\n".join(f"        {json.dumps(asdict(mark))}" for mark in marks)
    return f'      "{name}": [\n{rows}\n      ]' if marks else f'      "{name}": []'


def _entry(entry: Recording) -> str:
    file = json.dumps(entry.file, ensure_ascii=False)
    lists = ",\n".join(_lines(name, getattr(entry, name)) for name in ("points", "clicks", "cursor"))
    return f'    {{\n      "file": {file},\n{lists}\n    }}'


def save(project_dir: Path, new: Sequence[Recording]) -> None:
    """Write the new entries. Those of other clips stay."""
    path = path_of(project_dir)
    names = {Path(entry.file) for entry in new}
    kept = [entry for entry in screen_zoom.load(path).clips if Path(entry.file) not in names]
    content = ZoomFile((*kept, *new))
    with replacing(path) as unfinished:
        text = ",\n".join(map(_entry, content.clips))
        unfinished.write_text(f'{{\n  "clips": [\n{text}\n  ]\n}}\n', encoding="utf-8")
