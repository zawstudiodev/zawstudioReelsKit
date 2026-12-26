"""Focus points, clicks and cursor of screen recordings, kept in ``data/zoom.json`` in seconds of each recording."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import pairwise
from math import ceil, floor, inf
from pathlib import Path

from reelskit.film.clip_camera import Aim, Camera
from reelskit.film.clip_pointer import RING_S, Pointer, Spot
from reelskit.film.moves import Ease, Step, shown_steps
from reelskit.schema import build, read_object
from reelskit.standards import MAX_ZOOM

FILE_NAME = "zoom.json"
CUT_FRAMES = 0.001
FRAME_SHIFT = 0.2


@dataclass(frozen=True, slots=True)
class Clock:
    """Turns seconds of a video into frames of the scene that plays it from ``from_s`` on."""

    from_s: float
    fps: int

    def frame(self, second: float) -> float:
        return round((second - self.from_s) * self.fps, 6)

    def shown(self, second: float) -> int:
        """Return the first frame of the scene that shows the picture of this moment."""
        return floor(self.frame(second) + FRAME_SHIFT + 0.5)


@dataclass(frozen=True, slots=True)
class Mark:
    """Something that happens at one place of the picture. ``x`` and ``y`` are shares of its width and height."""

    time: float
    x: float
    y: float

    def __post_init__(self) -> None:
        if self.time < 0:
            raise ValueError("time cannot be negative")
        if not (0 <= self.x <= 1 and 0 <= self.y <= 1):
            raise ValueError("x and y must be from 0 to 1, so divide pixels by the width and the height of the picture")


@dataclass(frozen=True, slots=True, kw_only=True)
class Point(Mark):
    """Place where the camera arrives at ``time``, after a move of ``move_s`` seconds. Then it stays there."""

    zoom: float
    move_s: float = 0.8

    def __post_init__(self) -> None:
        Mark.__post_init__(self)
        if not 1 <= self.zoom <= MAX_ZOOM:
            raise ValueError(f"zoom must be from 1 (the widest view) to {MAX_ZOOM:g}")
        if self.move_s < 0:
            raise ValueError("move_s must be 0 (a cut) or more")


@dataclass(frozen=True, slots=True, kw_only=True)
class Recording:
    """What happens in one screen recording."""

    file: str
    points: tuple[Point, ...] = ()
    clicks: tuple[Mark, ...] = ()
    cursor: tuple[Mark, ...] = ()

    def __post_init__(self) -> None:
        if not (self.points or self.clicks or self.cursor):
            raise ValueError("needs points, clicks or cursor")
        for name in ("points", "clicks", "cursor"):
            marks: Sequence[Mark] = getattr(self, name)
            if any(later.time <= earlier.time for earlier, later in pairwise(marks)):
                raise ValueError(f"the times of {name} must grow")

    def camera(self, clock: Clock, count: int) -> Camera:
        """Return the way of the camera. It starts with the widest view and is at each point at its time.

        A move that would start before the last one is over starts right after it. One of 0 seconds is a cut.
        """
        steps: list[Step[Aim]] = []
        ready = -inf
        for point in self.points:
            arrival = clock.frame(point.time)
            start = max(arrival - max(point.move_s * clock.fps, CUT_FRAMES), ready)
            steps.append(Step(start, arrival - start, Aim(point.x, point.y, point.zoom)))
            ready = arrival
        first = Aim(self.points[0].x, self.points[0].y) if self.points else Aim(0.5, 0.5)
        first, shown = shown_steps(first, steps, count)
        return Camera(first, tuple(shown))

    def pointer(
        self, size: tuple[int, int], clock: Clock, count: int, ring_color: str | None, cursor_scale: float | None
    ) -> Pointer:
        """Return the cursor and the rings, also of a click shortly before the scene.

        Without a color there are no rings, without a scale there is no cursor.
        """
        clicks = [(ceil(clock.frame(click.time)), Spot(click.x, click.y)) for click in self.clicks if ring_color]
        shown = tuple(click for click in clicks if -RING_S * clock.fps <= click[0] < count)
        way = self._cursor_way(clock, count) if cursor_scale and self.cursor else None
        return Pointer(size, count, clock.fps, shown, ring_color or "", way, cursor_scale or 1)

    def _cursor_way(self, clock: Clock, count: int) -> tuple[Spot, tuple[Step[Spot], ...]]:
        frames = [clock.frame(mark.time) for mark in self.cursor]
        spots = [Spot(mark.x, mark.y) for mark in self.cursor]
        steps = [
            Step(start, end - start, spot, Ease.EVEN)
            for (start, end), spot in zip(pairwise(frames), spots[1:], strict=True)
        ]
        first, shown = shown_steps(spots[0], steps, count)
        return first, tuple(shown)


def require_one_entry(files: Iterable[str]) -> None:
    """Refuse a list of clips in which one file has two entries, because only the first one would count."""
    paths = list(map(Path, files))
    if twice := next((path for path in paths if paths.count(path) > 1), None):
        raise ValueError(f"{twice.as_posix()} has two entries, join them")


@dataclass(frozen=True, slots=True)
class ZoomFile:
    """Content of ``zoom.json``."""

    clips: tuple[Recording, ...]

    def __post_init__(self) -> None:
        require_one_entry(recording.file for recording in self.clips)

    def recording(self, file: str) -> Recording | None:
        return next((recording for recording in self.clips if Path(recording.file) == Path(file)), None)


def load(path: Path) -> ZoomFile:
    """Read the file. Without one no recording has points."""
    return build(ZoomFile, read_object(path), path.name) if path.is_file() else ZoomFile(())
