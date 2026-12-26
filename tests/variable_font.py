"""A small variable font for tests. Every letter is a box, so a test can calculate its width."""

from __future__ import annotations

import struct
from collections.abc import Mapping, Sequence
from pathlib import Path

UNITS = 1000
BOX_WIDTH = 500
GROWTH = {"wght": 200, "wdth": 400, "slnt": 0}
RANGES = {"wght": (100, 400, 900), "wdth": (100, 100, 200), "slnt": (-10, 0, 0)}
_GAP = 50
_HEIGHT = 700
_FIRST, _LAST = 0x21, 0x17F
_NAMES = {1: "Stand-in", 2: "Regular", 3: "Stand-in Regular", 4: "Stand-in Regular", 6: "StandIn", 256: "Axis"}


def _box() -> bytes:
    right = BOX_WIDTH - _GAP
    steps = struct.pack(">4h", _GAP, right - _GAP, 0, _GAP - right) + struct.pack(">4h", 0, 0, _HEIGHT, 0)
    return struct.pack(">5h", 1, _GAP, 0, right, _HEIGHT) + struct.pack(">2H", 3, 0) + b"\1" * 4 + steps


def _change(axes: Sequence[str], axis: str) -> bytes:
    """Describe how the box and its width change from the default to one end of an axis."""
    _, usual, high = RANGES[axis]
    peak = struct.pack(f">{len(axes)}h", *(((1 if high > usual else -1) << 14) * (tag == axis) for tag in axes))
    wider = GROWTH[axis]
    lean = 100 if axis == "slnt" else 0
    across = struct.pack(">B8h", 0x47, 0, wider, wider + lean, lean, 0, wider, 0, 0)
    data = b"\0" + across + b"\x87"
    return struct.pack(">2H", len(data), 0xA000) + peak + data


def _variations(axes: Sequence[str]) -> bytes:
    """Build the table ``gvar``, in which only the box changes."""
    changes = [_change(axes, axis) for axis in axes]
    size = 4 + 2 * len(axes)
    heads, bodies = b"".join(change[:size] for change in changes), b"".join(change[size:] for change in changes)
    box = struct.pack(">2H", len(axes), 4 + len(heads)) + heads + bodies
    box += b"\0" * (-len(box) % 4)
    start = 20 + 4 * 4
    head = struct.pack(">4HL2HL", 1, 0, len(axes), 0, start, 3, 1, start)
    return head + struct.pack(">4L", 0, 0, 0, len(box)) + box


def _axes(axes: Sequence[str]) -> bytes:
    head = struct.pack(">8H", 1, 0, 16, 2, len(axes), 20, 0, 4 + 4 * len(axes))
    fixed = ((tag.encode(), *(value * 65536 for value in RANGES[tag])) for tag in axes)
    return head + b"".join(struct.pack(">4s3l2H", *record, 0, 256) for record in fixed)


def _characters() -> bytes:
    """Map the space to glyph 1 and every other letter up to U+017F, which includes the Polish ones, to the box."""
    groups = struct.pack(">3L", 0x20, 0x20, 1)
    groups += b"".join(struct.pack(">3L", code, code, 2) for code in range(_FIRST, _LAST + 1))
    count = len(groups) // 12
    return struct.pack(">2H2HL", 0, 1, 3, 10, 12) + struct.pack(">2H3L", 12, 0, 16 + len(groups), 0, count) + groups


def _names() -> bytes:
    texts = {number: text.encode("utf-16-be") for number, text in _NAMES.items()}
    records, storage = b"", b""
    for number, text in texts.items():
        records += struct.pack(">6H", 3, 1, 0x409, number, len(text), len(storage))
        storage += text
    return struct.pack(">3H", 0, len(texts), 6 + len(records)) + records + storage


def _tables(axes: Sequence[str]) -> dict[bytes, bytes]:
    box = _box()
    box += b"\0" * (-len(box) % 4)
    right = BOX_WIDTH - _GAP
    style = struct.pack(">H", 4) + struct.pack(">h2H", BOX_WIDTH, 400, 5) + bytes(2 + 20 + 2 + 10 + 16) + b"TEST"
    style += struct.pack(">3H3h2H", 64, 0x20, _LAST, 800, -200, 0, 800, 200) + bytes(8)
    style += struct.pack(">2h3H", 500, _HEIGHT, 0, 0x20, 1)
    tables = {
        b"OS/2": style,
        b"cmap": _characters(),
        b"glyf": box,
        b"head": struct.pack(
            ">4LHH16x4h2H3h", 65536, 65536, 0, 0x5F0F3CF5, 3, UNITS, _GAP, 0, right, _HEIGHT, 0, 8, 2, 1, 0
        ),
        b"hhea": struct.pack(">L3hH11hH", 65536, 800, -200, 0, BOX_WIDTH, *([0] * 11), 3),
        b"hmtx": struct.pack(">6H", BOX_WIDTH, 0, BOX_WIDTH, 0, BOX_WIDTH, _GAP),
        b"loca": struct.pack(">4L", 0, 0, 0, len(box)),
        b"maxp": struct.pack(">L14H", 65536, 3, 4, 1, 0, 0, 1, *([0] * 8)),
        b"name": _names(),
        b"post": struct.pack(">L28x", 0x30000),
    }
    return tables | ({b"fvar": _axes(axes), b"gvar": _variations(axes)} if axes else {})


def _file(tables: Mapping[bytes, bytes]) -> bytes:
    place = 12 + 16 * len(tables)
    head, body = struct.pack(">LH6x", 65536, len(tables)), b""
    for tag, data in sorted(tables.items()):
        padded = data + b"\0" * (-len(data) % 4)
        total = sum(struct.unpack(f">{len(padded) // 4}L", padded)) & 0xFFFFFFFF
        head += struct.pack(">4s3L", tag, total, place + len(body), len(data))
        body += padded
    return head + body


def write_font(path: Path, *axes: str) -> Path:
    """Write a font with these axes. Without an axis it is an ordinary font."""
    path.write_bytes(_file(_tables(axes)))
    return path
