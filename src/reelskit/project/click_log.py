"""Reads the clicks and the way of the cursor from the log that a screen recorder saves next to its video."""

from __future__ import annotations

import json
from bisect import bisect_right
from collections.abc import Iterable
from dataclasses import dataclass
from operator import itemgetter
from pathlib import Path
from typing import Any

from reelskit.film.screen_zoom import Mark

ENDING = ".cursor.json"


@dataclass(frozen=True, slots=True)
class ClickLog:
    """Places in the picture, in seconds of the recording. Marks outside of the recorded screen are left out."""

    clicks: tuple[Mark, ...]
    cursor: tuple[Mark, ...]


def _in_seconds(mark: tuple[float, float, float]) -> tuple[float, float, float]:
    return mark[0] / 1000, mark[1], mark[2]


def _in_order(marks: Iterable[tuple[float, float, float]]) -> tuple[Mark, ...]:
    """Sort by time. Of several marks in the same thousandth of a second the last one stays."""
    inside = [(round(float(time), 3), x, y) for time, x, y in marks if time >= 0 and 0 <= x <= 1 and 0 <= y <= 1]
    return tuple(Mark(*mark) for mark in {mark[0]: mark for mark in sorted(inside)}.values())


def _open_screen(samples: list[dict[str, Any]]) -> ClickLog:
    """Read the samples of OpenScreen. Each of them has the place of the cursor, and some of them are a click."""
    clicks = [sample for sample in samples if sample.get("interactionType") == "click"]
    cursor = [sample for sample in samples if sample.get("visible", True)]
    place = itemgetter("timeMs", "cx", "cy")
    return ClickLog(_in_order(map(_in_seconds, map(place, clicks))), _in_order(map(_in_seconds, map(place, cursor))))


def _cap(log: dict[str, Any]) -> ClickLog:
    """Read the log of Cap. A click has no place of its own, so it gets the last one of the cursor before it."""
    moves = sorted(map(itemgetter("time_ms", "x", "y"), log["moves"]))
    clicks: list[tuple[float, float, float]] = []
    for time in (click["time_ms"] for click in log["clicks"] if click["down"]):
        if before := bisect_right(moves, time, key=itemgetter(0)):
            clicks.append((time, *moves[before - 1][1:]))
    return ClickLog(_in_order(map(_in_seconds, clicks)), _in_order(map(_in_seconds, moves)))


def _own(log: dict[str, Any]) -> ClickLog:
    clicks, cursor = (
        _in_order((mark["time"], mark["x"], mark["y"]) for mark in log.get(name, ())) for name in ("clicks", "cursor")
    )
    return ClickLog(clicks, cursor)


def _understood(log: Any) -> ClickLog:
    if isinstance(log, list) or "samples" in log:
        return _open_screen(log if isinstance(log, list) else log["samples"])
    return _cap(log) if "moves" in log else _own(log)


def read(path: Path) -> ClickLog:
    """Read the log of OpenScreen, of Cap, or a list of ``clicks`` with ``time``, ``x`` and ``y``."""
    try:
        found = _understood(json.loads(path.read_text(encoding="utf-8-sig")))
    except ValueError, KeyError, TypeError, AttributeError:
        found = ClickLog((), ())
    if not (found.clicks or found.cursor):
        raise ValueError(
            f"no clicks in {path}, it must be a log of OpenScreen or Cap, or hold clicks with time, x and y"
        )
    return found
