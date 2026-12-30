"""A window that moves over a video and shows a part of it in the whole place of the clip."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from reelskit.film.speed import Speed
from reelskit.standards import FOCUS_MOVE_S, FOCUS_ZOOM, MAX_FOCUS_POINTS, MAX_FOCUS_ZOOM, MAX_FOLLOW_POINTS

_SHAPE = "focus must be the path of a click log or points such as [[2.5, 640, 360, 2]] of second, x, y and zoom"


@dataclass(frozen=True, slots=True)
class Point:
    """Where the camera is at this second of the video. ``x`` and ``y`` are pixels of the video."""

    at: float
    x: float
    y: float
    zoom: float = FOCUS_ZOOM


@dataclass(frozen=True, slots=True)
class Window:
    """Part of the picture, in fractions of its width and height."""

    left: float
    top: float
    width: float
    height: float


@dataclass(frozen=True, slots=True)
class Key:
    """The camera reaches ``window`` at second ``at`` of the scene and leaves the last one ``move`` seconds before."""

    at: float
    move: float
    window: Window


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(_SHAPE)
    return float(value)


def points_of(value: object, limit: int = MAX_FOCUS_POINTS) -> tuple[Point, ...]:
    """Read points, given as lists or as objects with ``time``, ``x``, ``y`` and an optional ``zoom``."""
    if not isinstance(value, list | tuple) or not value:
        raise ValueError(_SHAPE)
    points: list[Point] = []
    for item in value:
        if isinstance(item, dict):
            if not {"time", "x", "y"} <= item.keys() or item.keys() - {"time", "x", "y", "zoom"}:
                raise ValueError(_SHAPE)
            item = [item["time"], item["x"], item["y"], *([item["zoom"]] if "zoom" in item else [])]
        if not isinstance(item, list | tuple) or len(item) not in (3, 4):
            raise ValueError(_SHAPE)
        points.append(Point(*map(_number, item)))
    if len(points) > limit:
        raise ValueError(f"focus has {len(points)} points, at most {limit} are allowed")
    if any(after.at <= before.at for before, after in pairwise(points)):
        raise ValueError("the times of focus must grow from point to point")
    if not all(1 <= point.zoom <= MAX_FOCUS_ZOOM for point in points):
        raise ValueError(f"the zoom of focus must be from 1 to {MAX_FOCUS_ZOOM:g}")
    return tuple(points)


def focus_points(value: object, root: Path) -> tuple[Point, ...]:
    """Read the field ``focus``: the points themselves or the path of a JSON file that holds them."""
    if not isinstance(value, str):
        return points_of(value)
    file = root / value
    if not file.is_file():
        raise ValueError(f"missing click log: {value}")
    try:
        return points_of(json.loads(file.read_text(encoding="utf-8-sig")))
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ValueError(f"the click log {value} is not valid JSON") from None


def saved_path(file: Path, clip: str) -> tuple[Point, ...]:
    """Read the path of one clip from ``reframe.json``."""
    if not file.is_file():
        raise ValueError(f"missing reframe file: {file.name}, run reels reframe or write it by hand")
    try:
        clips = json.loads(file.read_text(encoding="utf-8-sig"))["clips"]
        value = clips[clip]
    except (ValueError, TypeError, KeyError):
        raise ValueError(f"{file.name} has no path for the clip {clip}") from None
    if not isinstance(value, list) or not all(isinstance(item, list) and len(item) == 3 for item in value):
        raise ValueError(f"the path of {clip} in {file.name} must be points [second, x, y]")
    if any(after[0] <= before[0] for before, after in pairwise(value)):
        raise ValueError(f"the times of the path of {clip} must grow from point to point")
    return points_of([[*item, 1] for item in value], MAX_FOLLOW_POINTS)


def outside(points: Sequence[Point], size: tuple[int, int]) -> list[Point]:
    """Return the points that do not lie on a picture of this size."""
    return [point for point in points if not (0 <= point.x <= size[0] and 0 <= point.y <= size[1])]


def window_at(point: Point, source: tuple[int, int], place: tuple[int, int]) -> Window:
    """Return the window around the point, moved inside the picture where it would leave it."""
    shape = place[0] / place[1] * source[1] / source[0]
    width, height = min(shape, 1) / point.zoom, min(1 / shape, 1) / point.zoom
    left = min(max(point.x / source[0] - width / 2, 0), 1 - width)
    top = min(max(point.y / source[1] - height / 2, 0), 1 - height)
    return Window(left, top, width, height)


def keys(
    points: Sequence[Point],
    source: tuple[int, int],
    place: tuple[int, int],
    speed: Speed,
    from_s: float,
    length: float,
    follow: bool = False,
) -> list[Key]:
    """Put the points on the time of the scene.

    The camera holds still until it has to leave for the next point. A ``follow`` path is in motion between the points.
    """
    found: list[Key] = []
    for point in points:
        at = speed.output(point.at - from_s, length)
        gap = at - found[-1].at if found else FOCUS_MOVE_S
        move = gap if follow else min(FOCUS_MOVE_S, gap)
        found.append(Key(at, move, window_at(point, source, place)))
    return found


def _track(values: Sequence[float], path: Sequence[Key], second: str, follow: bool) -> str:
    terms = [f"{values[0]:.6f}"]
    for (before, value), key in zip(pairwise(values), path[1:], strict=True):
        if abs(value - before) < 1e-6:
            continue
        part = f"clip(({second}-{key.at - key.move:.4f})/{key.move:.4f},0,1)"
        eased = part if follow else f"{part}*{part}*(3-2*{part})"
        terms.append(f"{value - before:+.6f}*{eased}")
    return "".join(terms)


def window_filters(path: Sequence[Key], fps: int, follow: bool = False) -> list[str]:
    """Return the filters of ffmpeg that show the window of every frame in the whole picture."""
    second = f"(on/{fps})"
    windows = [key.window for key in path]
    left = f"W*({_track([window.left for window in windows], path, second, follow)})"
    top = f"H*({_track([window.top for window in windows], path, second, follow)})"
    right = f"{left}+W*({_track([window.width for window in windows], path, second, follow)})"
    bottom = f"{top}+H*({_track([window.height for window in windows], path, second, follow)})"
    corners = (left, top, right, top, left, bottom, right, bottom)
    names = ("x0", "y0", "x1", "y1", "x2", "y2", "x3", "y3")
    values = ":".join(f"{name}='{value}'" for name, value in zip(names, corners, strict=True))
    return [f"perspective={values}:sense=source:eval=frame:interpolation=cubic"]
