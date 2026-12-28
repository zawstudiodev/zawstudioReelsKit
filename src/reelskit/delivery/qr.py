"""A small QR code for a short address: bytes, error correction L and versions 1 to 5, which need one block."""

from __future__ import annotations

import struct
import zlib
from collections.abc import Callable

_DATA_WORDS = (19, 34, 55, 80, 108)
_CHECK_WORDS = (7, 10, 15, 20, 26)
_QUIET = 4
_MASKS: tuple[Callable[[int, int], bool], ...] = (
    lambda x, y: (x + y) % 2 == 0,
    lambda x, y: y % 2 == 0,
    lambda x, y: x % 3 == 0,
    lambda x, y: (x + y) % 3 == 0,
    lambda x, y: (x // 3 + y // 2) % 2 == 0,
    lambda x, y: x * y % 2 + x * y % 3 == 0,
    lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
    lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0,
)
_FINDER_LIKE = ("10111010000", "00001011101")


def _multiply(a: int, b: int) -> int:
    """Multiply in the field of 256 numbers that QR codes use."""
    product = 0
    for bit in range(7, -1, -1):
        product = (product << 1) ^ ((product >> 7) * 0x11D)
        product ^= ((b >> bit) & 1) * a
    return product


def check_words(data: list[int], count: int) -> list[int]:
    """Return the Reed-Solomon words that let a reader repair the data."""
    generator = [1]
    root = 1
    for _ in range(count):
        generator = [a ^ _multiply(b, root) for a, b in zip([*generator, 0], [0, *generator], strict=True)]
        root = _multiply(root, 2)
    remainder = [0] * count
    for word in data:
        factor = word ^ remainder.pop(0)
        remainder.append(0)
        remainder = [old ^ _multiply(new, factor) for old, new in zip(remainder, generator[1:], strict=True)]
    return remainder


def _words(text: bytes) -> tuple[int, list[int]]:
    """Return the version that fits the text and its data and check words."""
    version = next((number for number, size in enumerate(_DATA_WORDS, 1) if len(text) + 2 <= size), 0)
    if not version:
        raise ValueError(f"the address is too long for the code, it can have {_DATA_WORDS[-1] - 2} bytes")
    size = _DATA_WORDS[version - 1]
    bits = f"0100{len(text):08b}" + "".join(f"{byte:08b}" for byte in text) + "0000"
    data = [int(bits[start : start + 8], 2) for start in range(0, len(bits), 8)]
    data += [0xEC, 0x11] * size
    data = data[:size]
    return version, data + check_words(data, _CHECK_WORDS[version - 1])


def format_bits(mask: int) -> int:
    """Return the 15 bits that tell a reader the error correction L and the mask."""
    data = 0b01 << 3 | mask
    remainder = data
    for _ in range(10):
        remainder = (remainder << 1) ^ ((remainder >> 9) * 0x537)
    return (data << 10 | remainder) ^ 0x5412


def _place_format(grid: list[list[bool]], mask: int) -> None:
    size, bits = len(grid), format_bits(mask)
    first = [*((8, y) for y in (0, 1, 2, 3, 4, 5, 7, 8)), (7, 8), *((x, 8) for x in (5, 4, 3, 2, 1, 0))]
    second = [*((size - 1 - x, 8) for x in range(8)), *((8, size - 7 + y) for y in range(7))]
    for places in (first, second):
        for number, (x, y) in enumerate(places):
            grid[y][x] = bool(bits >> number & 1)
    grid[size - 8][8] = True


def _function_patterns(version: int) -> tuple[list[list[bool]], list[list[bool]]]:
    """Return the grid with the fixed patterns, and which of its places hold no data."""
    size = 17 + 4 * version
    grid = [[False] * size for _ in range(size)]
    taken = [[False] * size for _ in range(size)]

    def put(x: int, y: int, dark: bool) -> None:
        if 0 <= x < size and 0 <= y < size:
            grid[y][x], taken[y][x] = dark, True

    for index in range(size):
        put(6, index, index % 2 == 0)
        put(index, 6, index % 2 == 0)
    for center_x, center_y in ((3, 3), (size - 4, 3), (3, size - 4)):
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                put(center_x + dx, center_y + dy, max(abs(dx), abs(dy)) not in (2, 4))
    if version > 1:
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                put(size - 7 + dx, size - 7 + dy, max(abs(dx), abs(dy)) != 1)
    for index in range(9):
        for x, y in ((8, index), (index, 8), (size - 1 - index, 8) if index < 8 else (8, 8), (8, size - index)):
            if 0 <= x < size and 0 <= y < size and not taken[y][x]:
                put(x, y, False)
    return grid, taken


def data_places(taken: list[list[bool]]) -> list[tuple[int, int]]:
    """Return the places of the data in their order: two columns at a time from the right, up and then down."""
    size = len(taken)
    places = []
    upward = True
    for right in (*range(size - 1, 6, -2), 5, 3, 1):
        for y in reversed(range(size)) if upward else range(size):
            places += [(x, y) for x in (right, right - 1) if not taken[y][x]]
        upward = not upward
    return places


def _penalty(grid: list[list[bool]]) -> int:
    """Score what makes a code hard to read, as the standard does."""
    size = len(grid)
    lines = ["".join("1" if dark else "0" for dark in line) for line in (*grid, *zip(*grid, strict=True))]
    score = 0
    for line in lines:
        run = 1
        for before, now in zip(line, line[1:] + " ", strict=True):
            if now == before:
                run += 1
                continue
            score += run - 2 if run >= 5 else 0
            run = 1
        score += 40 * sum(line[start : start + 11] in _FINDER_LIKE for start in range(size - 10))
    for y in range(size - 1):
        for x in range(size - 1):
            score += 3 * (grid[y][x] == grid[y][x + 1] == grid[y + 1][x] == grid[y + 1][x + 1])
    dark = sum(map(sum, grid))
    return score + 10 * (abs(dark * 20 - size * size * 10) // (size * size))


def matrix(text: str) -> list[list[bool]]:
    """Return the code as rows of places, where True is dark."""
    version, words = _words(text.encode("utf-8"))
    blank, taken = _function_patterns(version)
    bits = [word >> (7 - bit) & 1 for word in words for bit in range(8)]
    for (x, y), bit in zip(data_places(taken), bits, strict=False):
        blank[y][x] = bool(bit)
    masked = []
    for number, flips in enumerate(_MASKS):
        grid = [[dark ^ (not taken[y][x] and flips(x, y)) for x, dark in enumerate(row)] for y, row in enumerate(blank)]
        _place_format(grid, number)
        masked.append(grid)
    return min(masked, key=_penalty)


def text_picture(grid: list[list[bool]], dark_on_light: bool) -> str:
    """Draw the code with half blocks, two rows in one line, with the quiet margin that readers need.

    With ``dark_on_light`` the blocks are the dark places, for a terminal that shows black on white. Without it they are
    the light places, for a terminal with a dark background.
    """
    side = len(grid) + 2 * _QUIET
    rows = [[False] * side for _ in range(side + side % 2)]
    for y, row in enumerate(grid):
        rows[y + _QUIET][_QUIET : _QUIET + len(row)] = row
    drawn = [[dark == dark_on_light for dark in row] for row in rows]
    blocks = {(False, False): " ", (True, False): "▀", (False, True): "▄", (True, True): "█"}
    return "\n".join(
        "".join(blocks[top, bottom] for top, bottom in zip(drawn[y], drawn[y + 1], strict=True))
        for y in range(0, len(drawn), 2)
    )


def modules(text: str) -> int:
    """Return how many places one side of the picture of a code has, with its quiet margin."""
    return len(matrix(text)) + 2 * _QUIET


def _with_margin(grid: list[list[bool]]) -> list[list[bool]]:
    side = len(grid) + 2 * _QUIET
    empty = [False] * side
    body = [[*empty[:_QUIET], *row, *empty[:_QUIET]] for row in grid]
    return [empty] * _QUIET + body + [empty] * _QUIET


def svg(grid: list[list[bool]], size: int) -> str:
    """Draw the code black on white, with its quiet margin, as an SVG picture of ``size`` pixels."""
    rows = _with_margin(grid)
    path = "".join(f"M{x} {y}h1v1h-1z" for y, row in enumerate(rows) for x, dark in enumerate(row) if dark)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 {len(rows)} {len(rows)}" shape-rendering="crispEdges">'
        f'<rect width="100%" height="100%" fill="#FFFFFF"/><path fill="#000000" d="{path}"/></svg>\n'
    )


def _chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png(grid: list[list[bool]], size: int) -> bytes:
    """Draw the code as a PNG with places of whole pixels, so its side is at most ``size``."""
    rows = _with_margin(grid)
    scale = size // len(rows)
    if scale < 1:
        raise ValueError(f"a code of this address needs at least {len(rows)} pixels")
    lines = (b"".join((b"\x00" if dark else b"\xff") * scale for dark in row) for row in rows)
    picture = b"".join((b"\x00" + line) * scale for line in lines)
    header = struct.pack(">IIBBBBB", len(rows) * scale, len(rows) * scale, 8, 0, 0, 0, 0)
    body = _chunk(b"IHDR", header) + _chunk(b"IDAT", zlib.compress(picture, 9)) + _chunk(b"IEND", b"")
    return b"\x89PNG\r\n\x1a\n" + body
