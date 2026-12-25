"""Named and free layouts of a scene with several clips or pictures, and the place of every slot in them."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from itertools import pairwise
from typing import Self

from reelskit.delivery.profiles import Zones
from reelskit.film.clip_fill import Fill
from reelskit.standards import MIN_SLOT_SIDE, SAFE_MARGIN

LAYOUTS = {"top-bottom": 2, "side-by-side": 2, "three-rows": 3, "picture-in-picture": 2, "window": 1}
CORNERS = ("top-left", "top-right", "bottom-left", "bottom-right")
AREAS = ("visible", "frame")
DEFAULT_CORNER = "top-right"
SMALL_WINDOW = (390, 520)


@dataclass(frozen=True, slots=True)
class Place:
    """Part of the frame that one slot fills."""

    x: int
    y: int
    w: int
    h: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Arrangement:
    """A layout by its ``name``, or free ``places`` with one for each slot."""

    name: str | None = None
    places: tuple[Place, ...] = ()
    corner: str | None = None
    area: str | None = None

    def __post_init__(self) -> None:
        if (self.name is None) != bool(self.places):
            raise ValueError(f"a layout needs either places or a name, one of: {', '.join(LAYOUTS)}")
        if self.name is not None and self.name not in LAYOUTS:
            raise ValueError(f"unknown layout '{self.name}', use one of: {', '.join(LAYOUTS)}")
        is_window = self.name == "picture-in-picture"
        for field, value, known, used in (
            ("corner", self.corner, CORNERS, is_window),
            ("area", self.area, AREAS, self.name is not None and not is_window),
        ):
            if value is not None and not used:
                raise ValueError(f"{field}: not used with {self.name or 'places'}")
            if value is not None and value not in known:
                raise ValueError(f"unknown {field} '{value}', use one of: {', '.join(known)}")

    @property
    def count(self) -> int:
        return len(self.places) if self.name is None else LAYOUTS[self.name]


@dataclass(frozen=True, slots=True, kw_only=True)
class Change(Arrangement):
    """The next layout of the same scene. The slots move to it from ``start`` on, or jump when ``move_s`` is 0."""

    start: float
    move_s: float = 0.5

    def __post_init__(self) -> None:
        Arrangement.__post_init__(self)
        if self.move_s < 0:
            raise ValueError("move_s cannot be negative")


@dataclass(frozen=True, slots=True)
class Window:
    """Place of a slot at one moment. ``aim`` is the height at which the focus point of its picture should be."""

    x: int
    y: int
    w: int
    h: int
    aim: int

    def grown(self, factor: float) -> Self:
        """Multiply the edges, not the size, so that the gaps between slots stay equal."""
        x, y, right, bottom = (round(edge * factor) for edge in (self.x, self.y, self.x + self.w, self.y + self.h))
        return replace(self, x=x, y=y, w=right - x, h=bottom - y, aim=round(self.aim * factor))

    def fitted(self, ratio: float) -> Self:
        """Shrink to the shape of a picture. It stays as near to the aim as the place allows."""
        w, h = min(self.w, round(self.h * ratio)), min(self.h, round(self.w / ratio))
        y = min(max(self.aim - h // 2, self.y), self.y + self.h - h)
        return replace(self, x=self.x + (self.w - w) // 2, y=y, w=w, h=h, aim=y + h // 2)

    def focus_height(self, ratio: float, share: float) -> int:
        """Return where the focus point of a picture is in the frame. The picture always covers the whole window."""
        height = max(self.h, self.w / ratio)
        return round(min(max(self.aim - share * height, self.y + self.h - height), self.y) + share * height)


@dataclass(frozen=True, slots=True)
class Stage:
    """Where every slot is from ``start`` on, after a move of ``move_s`` seconds."""

    start: float
    move_s: float
    windows: tuple[Window, ...]

    def grown(self, factor: float) -> Self:
        return replace(self, windows=tuple(window.grown(factor) for window in self.windows))


def _shared(start: int, length: int, count: int, gap: int) -> list[tuple[int, int]]:
    """Divide a length into equal parts with gaps between them. Each part is its start and its length."""
    edges = [start + round(index * (length + gap) / count) for index in range(count + 1)]
    return [(first, after - gap - first) for first, after in pairwise(edges)]


def _corner_window(corner: str, size: tuple[int, int], zones: Zones, margin: int) -> Place:
    width, height = SMALL_WINDOW
    side = max(margin, SAFE_MARGIN)
    vertical, horizontal = corner.split("-")
    x = side if horizontal == "left" else size[0] - side - width
    y = zones.top + margin if vertical == "top" else size[1] - zones.bottom - margin - height
    return Place(x, y, width, height)


def _named(arrangement: Arrangement, gap: int, margin: int, size: tuple[int, int], zones: Zones) -> list[Place]:
    """Return the slots of a named layout. In the area ``frame`` the outer slots reach the edges of the frame.

    The cuts stay in the uncovered part also then, so every slot keeps an equal share of it.
    """
    width, height = size
    if arrangement.name == "picture-in-picture":
        return [Place(0, 0, width, height), _corner_window(arrangement.corner or DEFAULT_CORNER, size, zones, margin)]
    top, bottom = zones.top + margin, height - zones.bottom - margin
    if arrangement.name == "side-by-side":
        columns = _shared(margin, width - 2 * margin, arrangement.count, gap)
        slots = [(x, top, w, bottom) for x, w in columns]
    else:
        rows = _shared(top, bottom - top, arrangement.count, gap)
        slots = [(margin, y, width - 2 * margin, y + h) for y, h in rows]
    if arrangement.area == "frame":
        outer = {top: margin, bottom: height - margin}
        slots = [(x, outer.get(y, y), w, outer.get(end, end)) for x, y, w, end in slots]
    return [Place(x, y, w, end - y) for x, y, w, end in slots]


def _aimed(place: Place, height: int, zones: Zones) -> Window:
    """Aim at the middle of the uncovered part of the place, or at its own middle when an app covers it all."""
    first, last = max(place.y, zones.top), min(place.y + place.h, height - zones.bottom)
    aim = (first + last) // 2 if first < last else place.y + place.h // 2
    return Window(place.x, place.y, place.w, place.h, aim)


def _with_hidden(rows: Sequence[Sequence[Window]], count: int, below: int) -> list[tuple[Window, ...]]:
    """Give every layout a window for every slot. A slot that it does not show waits below the frame."""
    complete: list[tuple[Window, ...]] = []
    for index, row in enumerate(rows):
        windows = list(row)
        for slot in range(len(row), count):
            nearest = [*reversed(rows[:index]), *rows[index + 1 :]]
            known = next(other[slot] for other in nearest if slot < len(other))
            windows.append(replace(known, y=below, aim=below + known.aim - known.y))
        complete.append(tuple(windows))
    return complete


@dataclass(frozen=True, slots=True, kw_only=True)
class SlotLayout(Fill):
    """Fields of a layout without its slots. The ``fill`` is what the slots leave free."""

    name: str | None = None
    places: tuple[Place, ...] = ()
    corner: str | None = None
    area: str | None = None
    gap: int = 16
    margin: int = 0
    radius: int = 0
    border: int = 0
    border_color: str = "#FFFFFF"
    shadow: int = 0
    changes: tuple[Change, ...] = ()

    @property
    def arrangements(self) -> tuple[Arrangement, ...]:
        first = Arrangement(name=self.name, places=self.places, corner=self.corner, area=self.area)
        return (first, *self.changes)

    def check_layout(self, slots: int) -> None:
        """Refuse values that contradict each other."""
        needed = max(arrangement.count for arrangement in self.arrangements)
        if slots != needed:
            raise ValueError(f"the number of slots is {slots}, the layout needs {needed}")
        if min(self.gap, self.margin, self.radius, self.border, self.shadow) < 0:
            raise ValueError("gap, margin, radius, border and shadow cannot be negative")
        if self.y is not None:
            raise ValueError("y: not used in a layout, use places for free positions")
        self.check_fill("contain")

    def check_times(self, start: float, end: float) -> None:
        """Refuse a change that is not over before the next one or before the end of the scene."""
        ready = start
        for number, change in enumerate(self.changes, start=1):
            if not ready <= change.start < end or round(change.start + change.move_s - end, 6) > 0:
                raise ValueError(
                    f"change {number} of the layout lasts from {change.start:g} to {change.start + change.move_s:g} s, "
                    f"it must be from {ready:g} to {end:g} s, in the time of the scene and after the change before it"
                )
            ready = round(change.start + change.move_s, 6)

    def arranged(self, count: int, start: float, size: tuple[int, int], zones: Zones) -> tuple[Stage, ...]:
        """Return the window of every slot in every layout of the scene."""
        rows = [
            [
                _aimed(place, size[1], zones)
                for place in arrangement.places or _named(arrangement, self.gap, self.margin, size, zones)
            ]
            for arrangement in self.arrangements
        ]
        times = [(start, 0.0), *((change.start, change.move_s) for change in self.changes)]
        complete = _with_hidden(rows, count, size[1] + self.shadow)
        return tuple(Stage(*time, windows) for time, windows in zip(times, complete, strict=True))


def place_problems(stages: Sequence[Stage], size: tuple[int, int], shadow: int = 0) -> list[str]:
    """Name the slots that are too small or leave the frame. A waiting slot is below it, with its shadow, on purpose."""
    width, height = size
    problems: list[str] = []
    for stage in stages:
        for number, window in enumerate(stage.windows, start=1):
            place = f"slot {number} is {window.w} x {window.h} px at x {window.x} and y {window.y}"
            if min(window.w, window.h) < MIN_SLOT_SIDE:
                problems.append(f"{place}, each side must be at least {MIN_SLOT_SIDE} px")
            elif window.y != height + shadow and (
                min(window.x, window.y) < 0 or window.x + window.w > width or window.y + window.h > height
            ):
                problems.append(f"{place}, it leaves the frame of {width} x {height} px")
    return list(dict.fromkeys(problems))
