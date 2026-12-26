"""Ways of the subjects of clips, kept in ``data/reframe.json`` in seconds of each video."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from reelskit.film.clip_camera import Aim, Camera
from reelskit.film.moves import Ease, Step
from reelskit.film.screen_zoom import CUT_FRAMES, Clock, Mark, require_one_entry
from reelskit.schema import build, read_object

FILE_NAME = "reframe.json"
ROUNDING_S = 0.01


@dataclass(frozen=True, slots=True, kw_only=True)
class PathPoint(Mark):
    """Place of the subject at ``time``. The crop moves there from the last one, or it jumps there at a ``cut``."""

    cut: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class Subject:
    """Way of the subject through one video. ``searched`` holds the parts in which a detector looked for it."""

    file: str
    points: tuple[PathPoint, ...]
    searched: tuple[tuple[float, float], ...] = ()

    def __post_init__(self) -> None:
        if not self.points:
            raise ValueError("needs at least one point")
        if any(later.time <= earlier.time for earlier, later in pairwise(self.points)):
            raise ValueError("the times of points must grow")
        if any(not 0 <= start < end for start, end in self.searched):
            raise ValueError("searched: every part needs its start and a later end")

    def places(self, clock: Clock) -> list[tuple[float, Aim]]:
        """Return the frame and the place of every point. One right after a cut waits until the film shows the cut."""
        found: list[tuple[float, Aim]] = []
        for point in self.points:
            frame = clock.shown(point.time) if point.cut else clock.frame(point.time)
            found.append((max(frame, found[-1][0] + 2 * CUT_FRAMES) if found else frame, Aim(point.x, point.y)))
        return found

    def camera(self, clock: Clock, count: int) -> Camera:
        """Return the way of the crop through a scene. Before the first point and after the last one it stands still.

        One more point on each side of the scene counts too, because it has a part in the speed at the next one.
        """
        places = self.places(clock)
        before, after = (sum(frame < limit for frame, _ in places) for limit in (0, count))
        shown = range(max(before - 2, 0), min(after + 2, len(places)))
        steps: list[Step[Aim]] = []
        for index in shown[1:]:
            (start, _), (end, aim) = places[index - 1 : index + 1]
            if self.points[index].cut:
                steps.append(Step(end - CUT_FRAMES, CUT_FRAMES, aim, Ease.EVEN))
            else:
                steps.append(Step(start, end - start, aim, Ease.FLOWING))
        return Camera(places[shown[0]][1], tuple(steps))

    def is_searched(self, start: float, end: float) -> bool:
        """Tell if the detector looked at this part of the video. A path written by hand needs no search."""
        edge = ROUNDING_S
        return not self.searched or any(first <= start + edge and end <= last + edge for first, last in self.searched)


@dataclass(frozen=True, slots=True)
class ReframeFile:
    """Content of ``reframe.json``."""

    clips: tuple[Subject, ...]

    def __post_init__(self) -> None:
        require_one_entry(subject.file for subject in self.clips)

    def subject(self, file: str) -> Subject | None:
        return next((subject for subject in self.clips if Path(subject.file) == Path(file)), None)


def load(path: Path) -> ReframeFile:
    """Read the file. Without one no clip has a path."""
    return build(ReframeFile, read_object(path), path.name) if path.is_file() else ReframeFile(())
