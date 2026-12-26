"""Reads what a TrueType or OpenType font says about itself: its version and its weights."""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

from reelskit.film.font import FontError, read_tables

REGULAR = 400
_VERSION = 5
_WINDOWS = 3
_WEIGHT_AXIS = b"wght"


@dataclass(frozen=True, slots=True)
class FontDetails:
    """``weight`` is the one that ffmpeg draws. ``weights`` is the range that a browser can choose from."""

    version: str
    weight: int
    weights: tuple[int, int]

    @property
    def is_variable(self) -> bool:
        return self.weights[0] < self.weights[1]


def _version(table: bytes) -> str:
    """Return the version from the names, without the build details after ``;``. The form for Windows comes first."""
    count, start = struct.unpack_from(">HH", table, 2)
    records = [struct.unpack_from(">6H", table, 6 + index * 12) for index in range(count)]
    found = [record for record in records if record[3] == _VERSION]
    for platform, _, _, _, size, offset in sorted(found, key=lambda record: record[0] != _WINDOWS):
        text = table[start + offset : start + offset + size]
        name = text.decode("utf-16-be" if platform in (0, _WINDOWS) else "latin-1", errors="replace")
        return name.partition(";")[0].strip().removeprefix("Version").strip()
    return ""


def _weights(table: bytes) -> tuple[int, int, int] | None:
    """Return the lowest, the default and the highest weight of a variable font."""
    start, _, count, size = struct.unpack_from(">4H", table, 4)
    axes = [struct.unpack_from(">4s3l", table, start + index * size) for index in range(count)]
    return next(
        ((low >> 16, usual >> 16, high >> 16) for tag, low, usual, high in axes if tag == _WEIGHT_AXIS),
        None,
    )


def read_details(path: Path) -> FontDetails:
    tables = read_tables(path, (b"name", b"OS/2", b"fvar"))
    try:
        version = _version(tables[b"name"]) if b"name" in tables else ""
        fixed = struct.unpack_from(">H", tables[b"OS/2"], 4)[0] if b"OS/2" in tables else REGULAR
        weights = _weights(tables[b"fvar"]) if b"fvar" in tables else None
    except struct.error:
        raise FontError("is damaged") from None
    low, usual, high = weights or (fixed, fixed, fixed)
    return FontDetails(version, usual, (low, high))
