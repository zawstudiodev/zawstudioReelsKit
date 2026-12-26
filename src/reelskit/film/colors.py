"""Colors as a text film writes them."""

from __future__ import annotations

import re

_HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")


def is_hex_color(value: str) -> bool:
    return _HEX_COLOR.match(value) is not None
