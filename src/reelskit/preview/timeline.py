"""Times of scenes, chapters and captions that the preview may change.

A change replaces only the digits of one number, so the rest of the file stays byte for byte.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

FIELDS = {"captions": ("start", "end"), "scenes": ("start", "end"), "chapters": ("start",)}
_DECODER = json.JSONDecoder()
_SPACE = " \t\r\n\ufeff"


def _skip(text: str, at: int, also: str = "") -> int:
    while at < len(text) and text[at] in _SPACE + also:
        at += 1
    return at


def value_span(text: str, keys: Sequence[str | int]) -> tuple[int, int]:
    """Return where the value of a path of keys stands. The last of two equal keys counts, as when JSON is read."""
    at = _skip(text, 0)
    for key in keys:
        opening, found, number = text[at], None, 0
        if opening != ("{" if isinstance(key, str) else "["):
            raise ValueError(f"the file has no {key!r}")
        at = _skip(text, at + 1)
        while text[at] not in "}]":
            name: str | int = number
            if opening == "{":
                name, at = _DECODER.raw_decode(text, at)
                at = _skip(text, at, ":")
            if name == key:
                found = at
            at = _skip(text, _DECODER.raw_decode(text, at)[1], ",")
            number += 1
        if found is None:
            raise ValueError(f"the file has no {key!r}")
        at = found
    return at, _DECODER.raw_decode(text, at)[1]


def written(value: float) -> str:
    value = round(value, 3)
    return str(int(value)) if value == int(value) else repr(value)


@dataclass(frozen=True, slots=True)
class Change:
    index: int
    field: str
    value: float


def parse(body: dict[str, Any], duration: float) -> tuple[str, list[Change]]:
    """Read an edit request. Only known fields of known tracks pass."""
    track, changes = body.get("track"), body.get("changes")
    if track not in FIELDS or not isinstance(changes, list) or not changes:
        raise ValueError("an edit names a track and its changes")
    found = []
    for change in changes:
        index, field, value = (change.get(key) for key in ("index", "field", "value"))
        if type(index) is not int or index < 0 or field not in FIELDS[track]:
            raise ValueError(f"only {' and '.join(FIELDS[track])} of {track} can change")
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= duration:
            raise ValueError(f"a time must be from 0 to {duration:g} s")
        found.append(Change(index, field, float(value)))
    return str(track), found


def items(path: Path, track: str) -> list[dict[str, Any]]:
    """Return the entries of a track as the file holds them. A missing or wrong file has none."""
    try:
        found = json.loads(path.read_bytes().decode("utf-8-sig"))[track]
    except (OSError, ValueError, LookupError, TypeError):
        return []
    fields = FIELDS[track]
    usable = isinstance(found, list) and all(
        isinstance(item, dict) and all(type(item.get(name)) in (int, float) for name in fields) for item in found
    )
    return found if usable else []


class History:
    """The changes of one session, the newest last."""

    def __init__(self) -> None:
        self._done: list[tuple[Path, bytes, bytes]] = []

    def __len__(self) -> int:
        return len(self._done)

    def apply(self, path: Path, track: str, changes: Sequence[Change], check: Callable[[], object]) -> None:
        """Write the changes, and take them back when ``check`` cannot read the result."""
        before = path.read_bytes()
        text = before.decode("utf-8")
        for change in changes:
            start, end = value_span(text, (track, change.index, change.field))
            text = text[:start] + written(change.value) + text[end:]
        found = json.loads(text.removeprefix("\ufeff"))[track]
        for change in changes:
            item = found[change.index]
            if "end" in FIELDS[track] and not item["start"] < item["end"]:
                raise ValueError("the start must come before the end")
        after = text.encode("utf-8")
        path.write_bytes(after)
        try:
            check()
        except (OSError, ValueError):
            path.write_bytes(before)
            raise
        self._done.append((path, before, after))

    def undo(self) -> None:
        if not self._done:
            raise ValueError("nothing to undo")
        path, before, after = self._done[-1]
        if path.read_bytes() != after:
            raise ValueError(f"{path.name} was changed since, so it is left as it is")
        path.write_bytes(before)
        self._done.pop()
