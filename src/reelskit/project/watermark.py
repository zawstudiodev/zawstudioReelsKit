"""The mark of a brand that stays in one corner of every film, set by ``watermark`` in the theme file."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from reelskit import schema
from reelskit.delivery.profiles import PLATFORMS, Ratio
from reelskit.project.assets import safe_relative_path
from reelskit.standards import (
    MAX_WATERMARK_SIZE,
    MIN_WATERMARK_OPACITY,
    MIN_WATERMARK_SIZE,
    WATERMARK_SIZE,
)

KEY = "watermark"
CORNERS = ("top-left", "top-right", "bottom-left", "bottom-right")
_SCRIPT = """if (window === window.top) document.addEventListener("DOMContentLoaded", () => {
  const mark = %s;
  const host = document.createElement("reels-watermark");
  host.style.cssText = "all: initial; position: fixed; z-index: 2147483647; pointer-events: none;" + mark.place;
  const picture = document.createElement("img");
  picture.src = mark.address;
  picture.style.cssText = "display: block; width: 100%%; height: auto;";
  host.attachShadow({ mode: "open" }).append(picture);
  document.documentElement.append(host);
});"""


@dataclass(frozen=True, slots=True)
class Watermark:
    """``size`` is the width of the picture as a share of the shorter side of the film."""

    file: str
    corner: str = "bottom-right"
    size: float = WATERMARK_SIZE
    opacity: float = 1.0

    def __post_init__(self) -> None:
        if self.corner not in CORNERS:
            raise ValueError(f"corner must be one of: {', '.join(CORNERS)}")
        if not MIN_WATERMARK_SIZE <= self.size <= MAX_WATERMARK_SIZE:
            raise ValueError(f"size must be from {MIN_WATERMARK_SIZE:g} to {MAX_WATERMARK_SIZE:g}")
        if not MIN_WATERMARK_OPACITY <= self.opacity <= 1:
            raise ValueError(f"opacity must be from {MIN_WATERMARK_OPACITY:g} to 1")
        safe_relative_path(self.file)


def read(raw: Any, where: str) -> Watermark:
    """Read the entry of the theme file. The path gets forward slashes, as every path of the theme has."""
    mark = schema.build(Watermark, raw, f"{where}: {KEY}")
    return Watermark(safe_relative_path(mark.file).as_posix(), mark.corner, mark.size, mark.opacity)


@dataclass(frozen=True, slots=True)
class Place:
    """The width of the mark and its distance from the two edges of its corner, in px of the picture."""

    width: int
    horizontal: tuple[str, int]
    vertical: tuple[str, int]


def place(mark: Watermark, ratio: Ratio, size: tuple[int, int]) -> Place:
    """Keep the mark inside the edges that no platform covers, at any output size of the film."""
    zoom = size[0] / ratio.width
    zones = PLATFORMS["all"].zones_for(ratio)
    edges = {name: round(getattr(zones, name) * zoom) for name in ("top", "bottom", "left", "right")}
    vertical, horizontal = mark.corner.split("-")
    return Place(round(mark.size * min(size)), (horizontal, edges[horizontal]), (vertical, edges[vertical]))


def page_script(mark: Watermark, ratio: Ratio) -> str:
    """Return the script that lays the mark over a film page. A shadow root keeps the styles of the page away."""
    spot = place(mark, ratio, (ratio.width, ratio.height))
    sides = "".join(f" {side}: {distance}px;" for side, distance in (spot.horizontal, spot.vertical))
    style = f"{sides} width: {spot.width}px; opacity: {mark.opacity:g};"
    return _SCRIPT % json.dumps({"place": style, "address": f"/{quote(mark.file)}"})
