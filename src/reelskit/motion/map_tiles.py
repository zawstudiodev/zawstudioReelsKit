"""Reads the map files that a film shows. The film server gives the tiles to ``motion/runtime/route-map.js``.

A map file is one PMTiles archive, version 3: https://github.com/protomaps/PMTiles/blob/main/spec/v3/spec.md
"""

from __future__ import annotations

import json
import math
import re
import struct
import zlib
from bisect import bisect_right
from functools import lru_cache
from html import unescape
from pathlib import Path
from typing import Any, NamedTuple
from urllib.parse import parse_qsl, urlsplit

from reelskit.project.used_assets import linked_files

SUFFIX = ".pmtiles"
INFO_REQUEST = "map-info"
TILE_REQUEST = "map-tile"
JSON_TYPE = "application/json"
TILE_TYPE = "application/octet-stream"
VECTOR = "vector"
RASTER = "raster"
_HEADER = struct.Struct("<7sB11Q6B4iB2i")
_START = b"PMTiles\x03"
_UNPACKED, _GZIP = 1, 2
_PACKINGS = {3: "brotli", 4: "zstd"}
_TILE_KINDS = {1: VECTOR, 2: RASTER, 3: RASTER, 4: RASTER, 5: RASTER}
_DEGREE = 10_000_000
_TOUCH = 1e-6
_MOST_STEPS = 4
_MOST_UNPACKED = 32 * 2**20
_GZIP_WINDOW = 31
_PLACE = re.compile(r"(\d{1,3})/(\d{1,10})/(\d{1,10})")
_TAG = re.compile(r"<[^>]*>")
_DAMAGED = (
    ArithmeticError,
    AttributeError,
    EOFError,
    LookupError,
    OSError,
    TypeError,
    ValueError,
    struct.error,
    zlib.error,
)


class MapFileError(Exception):
    """Raised for a map file that cannot be drawn. The film stops with this text."""


class Part(NamedTuple):
    """A part of the file."""

    start: int
    length: int
    is_packed: bool


class Entry(NamedTuple):
    """A line of a directory: ``run`` tiles with the same content, or a deeper directory when ``run`` is 0."""

    tile: int
    run: int
    length: int
    start: int


class MapFile(NamedTuple):
    """The header and the metadata of a map file."""

    path: Path
    root: Part
    leaves: int
    tiles: int
    tiles_are_packed: bool
    kind: str
    zooms: tuple[int, int]
    bounds: tuple[float, float, float, float]
    credit: str
    layers: tuple[str, ...]


def _read(path: Path, part: Part) -> bytes:
    if part.start + part.length > path.stat().st_size:
        raise EOFError
    with path.open("rb") as file:
        file.seek(part.start)
        content = file.read(part.length)
    if len(content) != part.length:
        raise EOFError
    return content


def _unpacked(content: bytes, is_packed: bool) -> bytes:
    if not is_packed:
        return content
    unpacker = zlib.decompressobj(_GZIP_WINDOW)
    found = unpacker.decompress(content, _MOST_UNPACKED)
    if not unpacker.eof:
        raise EOFError
    return found


def _plain_text(credit: object) -> str:
    """Return the credit without its tags, because map files often write it as a link."""
    return " ".join(unescape(_TAG.sub("", credit)).split()) if isinstance(credit, str) else ""


def _open(path: Path) -> MapFile:
    with path.open("rb") as file:
        header = file.read(_HEADER.size)
    if not header.startswith(_START) or len(header) < _HEADER.size:
        raise MapFileError(f"{path.name} is not a map in the format PMTiles, version 3")
    values = _HEADER.unpack(header)
    for packing in values[14:16]:
        if packing not in (_UNPACKED, _GZIP):
            how = f"with {_PACKINGS[packing]}" if packing in _PACKINGS else "in an unknown way"
            raise MapFileError(f"{path.name} is compressed {how}, and the kit reads only gzip")
    if values[16] not in _TILE_KINDS:
        raise MapFileError(f"{path.name} has tiles of an unknown type, use vector tiles in the format MVT or pictures")
    is_packed = values[14] == _GZIP
    about = json.loads(_unpacked(_read(path, Part(values[4], values[5], is_packed)), is_packed))
    west, south, east, north = (value / _DEGREE for value in values[19:23])
    return MapFile(
        path=path,
        root=Part(values[2], values[3], is_packed),
        leaves=values[6],
        tiles=values[8],
        tiles_are_packed=values[15] == _GZIP,
        kind=_TILE_KINDS[values[16]],
        zooms=(values[17], values[18]),
        bounds=(west, south, east, north),
        credit=_plain_text(about.get("attribution")),
        layers=tuple(layer["id"] for layer in about.get("vector_layers", ())),
    )


def open_map(path: Path) -> MapFile:
    """Read what the page must know before it draws a map file, or raise a MapFileError."""
    try:
        return _open(path)
    except _DAMAGED:
        raise MapFileError(f"{path.name} is damaged or was not fully copied") from None


def _numbers(content: bytes) -> list[int]:
    """Read numbers of a changing length: seven bits in each byte, and the highest bit says that more follow."""
    numbers = []
    number = shift = 0
    for byte in content:
        number |= (byte & 0x7F) << shift
        shift += 7
        if byte < 0x80:
            numbers.append(number)
            number = shift = 0
    return numbers


@lru_cache(maxsize=256)
def _directory(content: bytes, is_packed: bool) -> list[Entry]:
    """Read a directory. It has all tile numbers first, then all runs, all lengths and all places.

    The content is the key of the cache. The time of a file would not do, a file can be replaced within the same moment.
    """
    count, *numbers = _numbers(_unpacked(content, is_packed))
    entries: list[Entry] = []
    tile = end = 0
    for index in range(count):
        step, run, length, place = numbers[index : 4 * count : count]
        tile += step
        start = place - 1 if place else end
        end = start + length
        entries.append(Entry(tile, run, length, start))
    return entries


def tile_number(zoom: int, x: int, y: int) -> int:
    """Return the place of a tile in the file: all smaller zooms first, then along a Hilbert curve."""
    number = ((1 << 2 * zoom) - 1) // 3
    size = 1 << zoom
    half = size >> 1
    while half:
        right, down = bool(x & half), bool(y & half)
        number += half * half * ((3 * right) ^ down)
        if not down:
            if right:
                x, y = size - 1 - x, size - 1 - y
            x, y = y, x
        half >>= 1
    return number


def _latitude(y: float) -> float:
    return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y))))


def _is_covered(bounds: tuple[float, float, float, float], zoom: int, x: int, y: int) -> bool:
    """Tell whether the file promises content for a tile. Two areas that only touch do not count."""
    west, south, east, north = bounds
    size = 1 << zoom
    left, right = x / size * 360 - 180, (x + 1) / size * 360 - 180
    top, bottom = _latitude(y / size), _latitude((y + 1) / size)
    return min(right, east) - max(left, west) > _TOUCH and min(top, north) - max(bottom, south) > _TOUCH


def _find(source: MapFile, number: int) -> Part | None:
    part = source.root
    for _ in range(_MOST_STEPS):
        entries = _directory(_read(source.path, part), part.is_packed)
        place = bisect_right(entries, number, key=lambda entry: entry.tile) - 1
        if place < 0:
            return None
        entry = entries[place]
        if entry.run:
            is_inside = number < entry.tile + entry.run
            return Part(source.tiles + entry.start, entry.length, source.tiles_are_packed) if is_inside else None
        part = Part(source.leaves + entry.start, entry.length, source.root.is_packed)
    raise LookupError


def read_tile(source: MapFile, zoom: int, x: int, y: int) -> bytes:
    """Return one tile. An empty place inside a vector map is normal, everything else that is missing is an error."""
    name = source.path.name
    if not (source.zooms[0] <= zoom <= source.zooms[1] and 0 <= x < 1 << zoom and 0 <= y < 1 << zoom):
        raise MapFileError(f"{name} has no tile {zoom}/{x}/{y}")
    if not _is_covered(source.bounds, zoom, x, y):
        advice = "cut a larger area out of the full map, or show the route closer with zoom"
        raise MapFileError(f"{name} ends before the edge of the picture, so {advice}")
    try:
        part = _find(source, tile_number(zoom, x, y))
        if part is not None:
            return _unpacked(_read(source.path, part), part.is_packed)
    except _DAMAGED:
        raise MapFileError(f"{name} is damaged or was not fully copied, tile {zoom}/{x}/{y} cannot be read") from None
    if source.kind == VECTOR:
        return b""
    raise MapFileError(f"{name} has no tile {zoom}/{x}/{y}, so the picture would have a hole")


def answer(file: Path, address: str) -> tuple[str, bytes] | None:
    """Answer the requests of ``routeMap()`` with a content type and the content, or return None for any other one."""
    query = dict(parse_qsl(urlsplit(address).query, keep_blank_values=True))
    if INFO_REQUEST not in query and TILE_REQUEST not in query:
        return None
    found: dict[str, Any]
    try:
        source = open_map(file)
        if TILE_REQUEST in query:
            if not (place := _PLACE.fullmatch(query[TILE_REQUEST])):
                raise MapFileError(f"{file.name} was asked for a tile that is not written as zoom/x/y")
            zoom, x, y = map(int, place.groups())
            return TILE_TYPE, read_tile(source, zoom, x, y)
        found = {name: getattr(source, name) for name in ("kind", "zooms", "bounds", "credit", "layers")}
    except MapFileError as error:
        found = {"error": str(error)}
    return JSON_TYPE, json.dumps(found).encode()


def notes(film: Path, root: Path) -> list[str]:
    """Name the map files of a film that cannot be read, before a browser draws them."""
    found = []
    for file in sorted(linked_files([film], root)):
        if file.suffix.lower() == SUFFIX:
            try:
                open_map(file)
            except MapFileError as error:
                found.append(str(error))
    return found
