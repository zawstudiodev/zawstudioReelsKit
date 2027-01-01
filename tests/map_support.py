"""Makes small map files with invented content, so that the tests need no map of a real place.

``MAP_LIBRARY`` stands for MapLibre: the same names and the same map projection, but it only draws pictures, and late.
"""

import gzip
import json
import struct
from collections.abc import Mapping, Sequence
from typing import Any

from reelskit.motion.map_tiles import tile_number

WORLD = (-180.0, -85.0, 180.0, 85.0)
MVT, PNG = 1, 2
type Tile = tuple[int, int, int]
type Line = tuple[int, int, int, int]

MAP_LIBRARY = """
const protocols = {};
export const addProtocol = (name, load) => { protocols[name] = load; };
const height = (lat) => 0.5 - Math.asinh(Math.tan((lat * Math.PI) / 180)) / (2 * Math.PI);
const inWorld = ([lon, lat]) => [(lon + 180) / 360, height(lat)];

export class Map {
  constructor({ container, style }) {
    this.canvas = container.appendChild(document.createElement('canvas'));
    [this.canvas.width, this.canvas.height] = [container.clientWidth, container.clientHeight];
    [this.source] = Object.values(style.sources);
    [this.pictures, this.calls] = [{}, { error: [], idle: [] }];
  }
  on(name, call) { this.calls[name].push(call); }
  once(name, call) { this.on(name, call); }
  getBounds() { return { toArray: () => [[1, 2], [3, 4]] }; }
  cameraForBounds([low, high], { padding, maxZoom }) {
    const width = this.canvas.width - padding.left - padding.right;
    return { zoom: Math.min(maxZoom, Math.log2(width / (inWorld(high)[0] - inWorld(low)[0]) / 512)) };
  }
  jumpTo({ center, zoom, padding }) {
    [this.zoom, this.size] = [zoom, 512 * 2 ** zoom];
    const { left, right, top, bottom } = padding;
    const middle = [(this.canvas.width + left - right) / 2, (this.canvas.height + top - bottom) / 2];
    this.start = inWorld(center).map((value, i) => middle[i] - value * this.size);
  }
  project(place) {
    const [x, y] = inWorld(place).map((value, i) => this.start[i] + value * this.size);
    return { x, y };
  }
  async redraw() {
    const { minzoom, maxzoom, tiles: [address] } = this.source;
    const zoom = Math.max(minzoom, Math.min(maxzoom, Math.round(this.zoom + 1)));
    const step = this.size / 2 ** zoom;
    const shown = [this.canvas.width, this.canvas.height].map((length, i) => {
      const [first, last] = [-this.start[i], length - this.start[i]].map((edge) => Math.floor(edge / step));
      return Array.from({ length: last - first + 1 }, (_, more) => first + more);
    });
    const load = async (x, y) => {
      const url = address.replace('{z}', zoom).replace('{x}', x).replace('{y}', y);
      this.pictures[url] ??= await createImageBitmap(new Blob([(await protocols['reels-map']({ url })).data]));
      return [this.pictures[url], ...[x, y].map((tile, i) => this.start[i] + tile * step), step + 1, step + 1];
    };
    const report = (error) => this.calls.error.forEach((call) => call({ error }));
    const found = await Promise.all(shown[0].flatMap((x) => shown[1].map((y) => load(x, y).catch(report))));
    await new Promise((resolve) => setTimeout(resolve, 30));
    const drawing = this.canvas.getContext('2d');
    found.filter(Array.isArray).forEach((picture) => drawing.drawImage(...picture));
    this.calls.idle.splice(0).forEach((call) => call());
  }
}
"""


def _number(value: int) -> bytes:
    parts = []
    while value > 0x7F:
        parts.append(value & 0x7F | 0x80)
        value >>= 7
    return bytes([*parts, value])


def _directory(lines: Sequence[Line]) -> bytes:
    """Write lines of a tile number, a run, a length and a start. A start right after the previous tile becomes 0."""
    steps = [tile - before for (tile, *_), before in zip(lines, (0, *(line[0] for line in lines)), strict=False)]
    ends = (None, *(start + length for *_, length, start in lines))
    starts = [0 if start == end else start + 1 for (*_, start), end in zip(lines, ends, strict=False)]
    values = [len(lines), *steps, *(line[1] for line in lines), *(line[2] for line in lines), *starts]
    return gzip.compress(b"".join(map(_number, values)), mtime=0)


def map_file(
    tiles: Mapping[Tile, bytes],
    *,
    kind: int = MVT,
    bounds: tuple[float, float, float, float] = WORLD,
    zooms: tuple[int, int] | None = None,
    leaf: int = 0,
    packings: tuple[int, int] = (2, 2),
    **metadata: Any,
) -> bytes:
    """Build a PMTiles file. Equal tiles next to each other share one line, and ``leaf`` splits the directory."""
    lines: list[Line] = []
    content = b""
    for number, tile in sorted((tile_number(*place), tile) for place, tile in tiles.items()):
        packed = gzip.compress(tile, mtime=0)
        if lines and number == lines[-1][0] + lines[-1][1] and content.endswith(packed):
            lines[-1] = (lines[-1][0], lines[-1][1] + 1, *lines[-1][2:])
            continue
        lines.append((number, 1, len(packed), len(content)))
        content += packed
    leaves = b""
    if leaf:
        parts = [lines[first : first + leaf] for first in range(0, len(lines), leaf)]
        lines = []
        for part in parts:
            packed = _directory(part)
            lines.append((part[0][0], 0, len(packed), len(leaves)))
            leaves += packed
    root, about = _directory(lines), gzip.compress(json.dumps(metadata).encode(), mtime=0)
    places = []
    start = 127
    for part_of_file in (root, about, leaves, content):
        places += [start, len(part_of_file)]
        start += len(part_of_file)
    low, high = zooms or (min(zoom for zoom, *_ in tiles), max(zoom for zoom, *_ in tiles))
    edges = [round(degrees * 10_000_000) for degrees in bounds]
    counts, middle = (len(tiles), len(lines), len(lines)), (low, 0, 0)
    header = struct.pack(
        "<7sB11Q6B4iB2i", b"PMTiles", 3, *places, *counts, 1, *packings, kind, low, high, *edges, *middle
    )
    return header + root + about + leaves + content
