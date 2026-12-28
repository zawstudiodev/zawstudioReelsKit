"""Points of the ``route()`` block of an animated film, prepared from GPX or GeoJSON without a network."""

from __future__ import annotations

import json
import math
from itertools import pairwise
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from reelskit.standards import ROUTE_PADDING, ROUTE_WIDTH

Point = tuple[float, float]
MAX_LATITUDE = 85.0511
TOLERANCE = 1.0


def read_lines(path: Path) -> list[list[Point]]:
    """Return the lines of a GPX or GeoJSON file as (longitude, latitude) points."""
    text = path.read_text(encoding="utf-8-sig")
    try:
        lines = _gpx(text) if path.suffix.lower() == ".gpx" else _geojson(json.loads(text))
        usable = [[_point(*pair[:2]) for pair in line] for line in lines if len(line) > 1]
    except (ElementTree.ParseError, KeyError, TypeError, ValueError, AttributeError) as error:
        raise ValueError(f"{path.name} is not a readable GPX or GeoJSON file: {error}") from error
    if not usable:
        raise ValueError(f"{path.name} holds no line of two points or more")
    return usable


def _point(longitude: Any, latitude: Any) -> Point:
    point = (float(longitude), float(latitude))
    if not (-180 <= point[0] <= 180 and -90 <= point[1] <= 90):
        raise ValueError(f"point {point} is not a longitude and a latitude")
    return point


def _gpx(text: str) -> list[list[Any]]:
    lines: list[list[Any]] = []
    for node in ElementTree.fromstring(text).iter():
        if node.tag.rsplit("}", 1)[-1] in ("trkseg", "rte"):
            lines.append(
                [(child.attrib["lon"], child.attrib["lat"]) for child in node if child.tag.endswith(("trkpt", "rtept"))]
            )
    return lines


def _geojson(node: dict[str, Any]) -> list[list[Any]]:
    kind, coordinates = node["type"], node.get("coordinates")
    if kind == "FeatureCollection":
        return [line for feature in node["features"] for line in _geojson(feature)]
    if kind == "Feature":
        return _geojson(node["geometry"]) if node["geometry"] else []
    if kind == "GeometryCollection":
        return [line for geometry in node["geometries"] for line in _geojson(geometry)]
    if kind == "LineString":
        return [coordinates or []]
    if kind in ("MultiLineString", "Polygon"):
        return list(coordinates or [])
    if kind == "MultiPolygon":
        return [ring for polygon in coordinates or [] for ring in polygon]
    return []


def _mercator(point: Point, around: float) -> Point:
    longitude = (point[0] - around + 180) % 360 - 180
    latitude = math.radians(max(-MAX_LATITUDE, min(MAX_LATITUDE, point[1])))
    return math.radians(longitude), -math.asinh(math.tan(latitude))


def simplify(points: list[Point], tolerance: float = TOLERANCE) -> list[Point]:
    """Drop the points that move the line by less than the tolerance (Douglas-Peucker)."""
    keep = {0, len(points) - 1}
    open_spans = [(0, len(points) - 1)]
    while open_spans:
        first, last = open_spans.pop()
        (ax, ay), (bx, by) = points[first], points[last]
        dx, dy = bx - ax, by - ay
        length = dx * dx + dy * dy
        farthest, distance = 0, tolerance
        for index in range(first + 1, last):
            px, py = points[index]
            along = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length)) if length else 0.0
            away = math.hypot(px - ax - along * dx, py - ay - along * dy)
            if away > distance:
                farthest, distance = index, away
        if farthest:
            keep.add(farthest)
            open_spans += [(first, farthest), (farthest, last)]
    return [points[index] for index in sorted(keep)]


def document(route: list[list[Point]], outline: list[list[Point]], credit: str, height: int) -> dict[str, Any]:
    """Project the lines and fit them into the box of the block."""
    if not credit.strip():
        raise ValueError("--credit needs the text that names the source of the map data")
    if height <= 2 * ROUTE_PADDING:
        raise ValueError(f"--height must be above {2 * ROUTE_PADDING}")
    around = route[0][0][0]
    flat = [[[_mercator(point, around) for point in line] for line in group] for group in (route, outline)]
    everything = [point for group in flat for line in group for point in line]
    left, top = min(x for x, _ in everything), min(y for _, y in everything)
    width = max(x for x, _ in everything) - left
    tall = max(y for _, y in everything) - top
    if not width and not tall:
        raise ValueError("all points of the route are in one place")
    boxes = (ROUTE_WIDTH - 2 * ROUTE_PADDING, height - 2 * ROUTE_PADDING)
    scale = min(box / size for box, size in zip(boxes, (width, tall), strict=True) if size)
    start = ((ROUTE_WIDTH - width * scale) / 2, (height - tall * scale) / 2)

    def fit(line: list[Point]) -> list[list[float]]:
        placed = [(start[0] + (x - left) * scale, start[1] + (y - top) * scale) for x, y in line]
        return [[round(x, 1), round(y, 1)] for x, y in simplify(placed)]

    lines, shapes = ([fit(line) for line in group] for group in flat)
    if not any(a != b for line in lines for a, b in pairwise(line)):
        raise ValueError("the route is too short to see next to the outline")
    return {"width": ROUTE_WIDTH, "height": height, "route": lines, "outline": shapes, "credit": credit.strip()}
