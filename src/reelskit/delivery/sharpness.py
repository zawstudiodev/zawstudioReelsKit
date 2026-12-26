"""Measures how soft the edges of a picture are, with the blurdetect filter of ffmpeg."""

from __future__ import annotations

import re
from pathlib import Path

from reelskit.delivery.runner import run_ffmpeg
from reelskit.standards import LAYOUT_SIZE

_FILTER = (
    f"scale={LAYOUT_SIZE[0]}:-2,format=yuv420p,blurdetect=block_width=32:block_height=32:block_pct=80,"
    "metadata=print:key=lavfi.blur:file=-"
)
_WIDTH = re.compile(r"lavfi\.blur=(\d+\.\d+)")


def edge_width(picture: Path) -> float | None:
    """Return the usual width of the edges in pixels of a 1080 px wide picture, or None without any edge."""
    report = run_ffmpeg("-i", picture, "-vf", _FILTER, "-frames:v", "1", "-f", "null", "-").decode("utf-8", "replace")
    width = _WIDTH.search(report)
    return float(width[1]) if width else None
