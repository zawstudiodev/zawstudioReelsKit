"""Write ``examples/assets/models/bottle.glb``, the bottle of this example, with the standard library only."""

from __future__ import annotations

import itertools
import json
import math
import struct
from pathlib import Path
from typing import Any

SEGMENTS = 96
GLASS = ((0.04, 0.22, 0.20), 0.25)
LABEL = ((0.92, 0.86, 0.72), 0.8)
CAP = ((0.80, 0.22, 0.10), 0.45)
MARK = ((0.04, 0.05, 0.07), 0.6)

PARTS = (
    (GLASS, ((0.0, 0.0), (0.55, 0.0))),
    (GLASS, ((0.55, 0.0), (0.60, 0.04), (0.62, 0.10), (0.62, 0.50))),
    (LABEL, ((0.625, 0.50), (0.625, 1.40))),
    (GLASS, ((0.62, 1.40), (0.62, 1.72), (0.58, 1.86), (0.48, 1.98), (0.30, 2.10), (0.23, 2.20), (0.22, 2.55))),
    (CAP, ((0.22, 2.55), (0.27, 2.55))),
    (CAP, ((0.27, 2.55), (0.27, 2.85))),
    (CAP, ((0.27, 2.85), (0.0, 2.85))),
)

Point = tuple[float, float, float]
Mesh = tuple[list[Point], list[Point], list[int]]


def _normals(profile: tuple[tuple[float, float], ...]) -> list[tuple[float, float]]:
    sides = []
    for (r0, y0), (r1, y1) in itertools.pairwise(profile):
        length = math.hypot(r1 - r0, y1 - y0)
        sides.append(((y1 - y0) / length, (r0 - r1) / length))
    result = []
    for index in range(len(profile)):
        near = sides[max(0, index - 1) : index + 1]
        x, y = sum(side[0] for side in near), sum(side[1] for side in near)
        length = math.hypot(x, y)
        result.append((x / length, y / length))
    return result


def _lathe(profile: tuple[tuple[float, float], ...], sweep: tuple[float, float] = (0.0, math.tau)) -> Mesh:
    positions: list[Point] = []
    normals: list[Point] = []
    start, end = sweep
    for column in range(SEGMENTS + 1):
        angle = start + (end - start) * column / SEGMENTS
        sine, cosine = math.sin(angle), math.cos(angle)
        for (radius, height), (out, up) in zip(profile, _normals(profile), strict=True):
            positions.append((radius * sine, height, radius * cosine))
            normals.append((out * sine, up, out * cosine))
    rows = len(profile)
    indices: list[int] = []
    for column in range(SEGMENTS):
        for row in range(rows - 1):
            low = column * rows + row
            right = low + rows
            indices += [low, right, right + 1, low, right + 1, low + 1]
    return positions, normals, indices


def build() -> bytes:
    """Return the bytes of the GLB file."""
    meshes = [(look, _lathe(profile)) for look, profile in PARTS]
    meshes.append((MARK, _lathe(((0.628, 0.78), (0.628, 1.12)), (-0.55, 0.55))))
    data = bytearray()
    views: list[dict[str, Any]] = []
    accessors: list[dict[str, Any]] = []
    materials: list[dict[str, Any]] = []
    primitives: list[dict[str, Any]] = []

    def add(values: list[Any], kind: str, component: int, code: str, target: int) -> int:
        flat = [item for value in values for item in (value if isinstance(value, tuple) else (value,))]
        block = struct.pack(f"<{len(flat)}{code}", *flat)
        views.append({"buffer": 0, "byteOffset": len(data), "byteLength": len(block), "target": target})
        data.extend(block + b"\0" * (-len(block) % 4))
        entry: dict[str, Any] = {
            "bufferView": len(views) - 1,
            "componentType": component,
            "count": len(values),
            "type": kind,
        }
        if target == 34962:
            entry["min"] = [round(min(value[axis] for value in values), 6) for axis in range(3)]
            entry["max"] = [round(max(value[axis] for value in values), 6) for axis in range(3)]
        accessors.append(entry)
        return len(accessors) - 1

    for (color, roughness), (positions, normals, indices) in meshes:
        surface = {"baseColorFactor": [*color, 1.0], "metallicFactor": 0.0, "roughnessFactor": roughness}
        materials.append({"pbrMetallicRoughness": surface, "doubleSided": True})
        attributes = {
            "POSITION": add(positions, "VEC3", 5126, "f", 34962),
            "NORMAL": add(normals, "VEC3", 5126, "f", 34962),
        }
        index = add(indices, "SCALAR", 5123, "H", 34963)
        primitives.append({"attributes": attributes, "indices": index, "material": len(materials) - 1})
    document = {
        "asset": {"version": "2.0", "generator": "make_model.py"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": primitives}],
        "materials": materials,
        "accessors": accessors,
        "bufferViews": views,
        "buffers": [{"byteLength": len(data)}],
    }
    text = json.dumps(document, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    total = 12 + 8 + len(text) + 8 + len(data)
    head = struct.pack("<III", 0x46546C67, 2, total)
    return head + struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(data), 0x004E4942) + data


if __name__ == "__main__":
    target = Path(__file__).parent.parent / "assets" / "models" / "bottle.glb"
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(build())
