"""Small PNG pictures that ffmpeg reads one after the other from a file, such as masks and rings."""

from __future__ import annotations

import zlib
from collections.abc import Iterable, Sequence
from itertools import pairwise
from struct import pack


def _chunk(kind: bytes, data: bytes) -> bytes:
    return pack(">I", len(data)) + kind + data + pack(">I", zlib.crc32(kind + data))


def png(size: tuple[int, int], rows: Iterable[bytes], *, has_colors: bool = False) -> bytes:
    """Return a picture of gray pixels, or of pixels with red, green, blue and alpha."""
    header = pack(">IIBBBBB", *size, 8, 6 if has_colors else 0, 0, 0, 0)
    pixels = zlib.compress(b"".join(b"\0" + row for row in rows), level=1)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", header) + _chunk(b"IDAT", pixels) + _chunk(b"IEND", b"")


def opened(name: str, pixels: str, frames: Sequence[int], fps: int) -> str:
    """Return the filters that read a file. Each picture has its frame of the scene and stays until the next one.

    The time base of the film is needed, because the file has one of 1/25 s, too coarse for 30 or 60 fps.
    """
    pauses = [frame - before - 1 for before, frame in pairwise([-1, *frames])]
    late = "".join(f"+{pause}*gte(N,{index})" for index, pause in enumerate(pauses) if pause)
    return f"movie={name}:f=png_pipe,format={pixels},settb=1/{fps},setpts='N{late}'"
