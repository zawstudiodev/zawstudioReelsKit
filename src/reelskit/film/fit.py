"""The largest size at which a text with ``fit`` stays between the sides of the frame."""

from __future__ import annotations

from dataclasses import replace

from reelskit.delivery.profiles import Platform, Ratio
from reelskit.film.font import Font
from reelskit.film.layout import TextBlock, line_widths
from reelskit.standards import SAFE_MARGIN


def free_width(align: str, platform: Platform, ratio: Ratio) -> int:
    """Return the widest line that leaves free the margins and the buttons that the platform draws at a side."""
    zones = platform.zones_for(ratio)
    sides = {
        "left": SAFE_MARGIN + zones.right,
        "center": 2 * max(zones.left, zones.right),
        "right": SAFE_MARGIN + zones.left,
    }
    return ratio.width - sides[align]


def fitting_size(block: TextBlock, font: Font | None, platform: Platform, ratio: Ratio) -> int:
    """Return the size of the text, made smaller only as far as its widest line needs."""
    limit = free_width(block.align, platform, ratio) - 2 * block.reach

    def width(size: int) -> float:
        return max(line_widths(replace(block, size=size), font), default=0)

    size = block.size
    if size > 0 and width(size) > limit:
        size = int(size * limit / width(size))
        while size > 0 and width(size) > limit:
            size -= 1
    return size
