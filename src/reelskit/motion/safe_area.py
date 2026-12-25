"""Finds text of an animated film that stays outside the safe area. ``text_boxes.js`` reads the boxes from the page."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from operator import attrgetter
from pathlib import Path

from reelskit.delivery.profiles import Zones
from reelskit.motion.camera import Camera
from reelskit.motion.spec import MotionSpec
from reelskit.standards import (
    LAYOUT_SIZE,
    OUTSIDE_LIMIT_S,
    OUTSIDE_STEP_S,
    OUTSIDE_TOLERANCE,
    SAFE_MARGIN,
    VISIBLE_OPACITY,
)

MAX_MESSAGES = 10
MAX_QUOTE = 40
SCRIPT = Path(__file__).with_name("text_boxes.js")


@dataclass(frozen=True, slots=True)
class TextBox:
    """Painted box of one text in layout pixels. ``element`` is the place of its HTML element in the page."""

    element: str
    text: str
    left: float
    top: float
    right: float
    bottom: float


@dataclass(frozen=True, slots=True)
class Moment:
    time: float
    boxes: tuple[TextBox, ...]


@dataclass(frozen=True, slots=True)
class _Edge:
    """Edge of a text that is the farthest outside at one moment. A negative distance means inside."""

    distance: float
    side: str = ""
    position: float = 0
    limit: int = 0
    time: float = 0
    text: str = ""

    def __str__(self) -> str:
        quote = self.text if len(self.text) <= MAX_QUOTE else f"{self.text[:MAX_QUOTE].rstrip()}..."
        edge = f"its {self.side} edge is at {self.position:.0f} px, the limit is {self.limit} px"
        return f'"{quote}" leaves the safe area by {self.distance:.0f} px at {self.time:g} s: {edge}'


_ABSENT = _Edge(-math.inf)
_distance = attrgetter("distance")


def look(spec: MotionSpec, camera: Camera) -> list[Moment]:
    """Read the boxes of all visible texts at moments that are close enough to notice every longer stay outside."""
    script = SCRIPT.read_text(encoding="utf-8")
    times = (round(index * OUTSIDE_STEP_S, 3) for index in range(math.ceil(spec.duration / OUTSIDE_STEP_S)))
    return [Moment(time, tuple(TextBox(**box) for box in camera.ask(time, script, VISIBLE_OPACITY))) for time in times]


def _worst_edge(box: TextBox, time: float, zones: Zones) -> _Edge:
    width, height = LAYOUT_SIZE
    right, bottom = width - SAFE_MARGIN, height - zones.bottom
    edges = (
        _Edge(SAFE_MARGIN - box.left, "left", box.left, SAFE_MARGIN, time, box.text),
        _Edge(box.right - right, "right", box.right, right, time, box.text),
        _Edge(zones.top - box.top, "top", box.top, zones.top, time, box.text),
        _Edge(box.bottom - bottom, "bottom", box.bottom, bottom, time, box.text),
    )
    return max(edges, key=_distance)


def _lasting(edges: Sequence[_Edge]) -> _Edge:
    """Return the farthest edge that the text keeps for the whole time limit.

    A text that flies through the margin is far outside, but only for a moment, so it does not count.
    """
    count = round(OUTSIDE_LIMIT_S / OUTSIDE_STEP_S)
    stays = (min(edges[start : start + count], key=_distance) for start in range(len(edges) - count + 1))
    return max(stays, key=_distance, default=_ABSENT)


def problems(moments: Sequence[Moment], zones: Zones) -> list[str]:
    """Return one message for each text that stays outside the margins or under the interface of the platform."""
    tracks: dict[str, list[_Edge]] = {}
    for index, moment in enumerate(moments):
        for box in moment.boxes:
            track = tracks.setdefault(box.element, [_ABSENT] * len(moments))
            track[index] = _worst_edge(box, moment.time, zones)
    found = [edge for edge in map(_lasting, tracks.values()) if edge.distance > OUTSIDE_TOLERANCE]
    messages = [str(edge) for edge in sorted(found, key=attrgetter("time"))]
    if len(messages) > MAX_MESSAGES:
        messages[MAX_MESSAGES:] = [f"{len(messages) - MAX_MESSAGES} more texts leave the safe area"]
    return messages
