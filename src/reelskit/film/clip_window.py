"""Draws a clip in the slot of a layout: its place in every frame, its round corners and its border."""

from __future__ import annotations

import zlib
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from itertools import pairwise
from math import floor, hypot
from struct import pack
from typing import NamedTuple, Self

from reelskit.delivery.timing import first_frame
from reelskit.film.clip_layout import SlotLayout, Stage, Window
from reelskit.film.moves import Move, Track

MIDDLE = (0.5, 0.5)
SCALE_FLAGS = "bicubic+accurate_rnd+full_chroma_int"


class Rectangle(NamedTuple):
    """Rectangle with round corners in a mask. It can leave the picture."""

    x: int
    y: int
    w: int
    h: int
    radius: int


def _rounded(value: float) -> int:
    """Round a half always up."""
    return floor(value + 0.5)


def _corner(radius: int, depth: int) -> list[int]:
    """Return how much of each pixel of a corner is inside, from 0 to 255, in the line at this depth."""
    distances = (hypot(radius - step - 0.5, radius - depth - 0.5) for step in range(radius))
    return [round(255 * min(max(radius - distance + 0.5, 0), 1)) for distance in distances]


def _mask_rows(size: tuple[int, int], shape: Rectangle) -> Iterator[bytes]:
    """Draw the rectangle in white on black, line by line."""
    width, height = size
    empty, left, hidden = bytes(width), max(shape.x, 0), max(-shape.x, 0)
    full = bytes(left) + b"\xff" * (shape.w - hidden)
    for row in range(height):
        depth = min(row - shape.y, shape.y + shape.h - 1 - row)
        if depth < 0:
            yield empty
        elif depth >= shape.radius:
            yield full[:width].ljust(width, b"\0")
        else:
            corner = _corner(shape.radius, depth)
            line = bytes([*corner, *[255] * (shape.w - 2 * shape.radius), *reversed(corner)])
            yield (bytes(left) + line[hidden:])[:width].ljust(width, b"\0")


def _chunk(kind: bytes, data: bytes) -> bytes:
    return pack(">I", len(data)) + kind + data + pack(">I", zlib.crc32(kind + data))


def _mask(size: tuple[int, int], shape: Rectangle) -> bytes:
    """Return a gray PNG picture."""
    header = pack(">IIBBBBB", *size, 8, 0, 0, 0, 0)
    pixels = zlib.compress(b"".join(b"\0" + row for row in _mask_rows(size, shape)), level=1)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", header) + _chunk(b"IDAT", pixels) + _chunk(b"IEND", b"")


@dataclass(frozen=True, slots=True)
class SlotView:
    """Way of one slot through its scene. ``moves`` holds the first frame and the length of each move."""

    windows: tuple[Window, ...]
    moves: tuple[tuple[int, int], ...]
    frame: tuple[int, int]
    radius: int
    border: int
    border_color: str

    def fitted(self, ratio: float) -> Self:
        """Give every window the shape of the picture, so that the whole picture is visible."""
        return replace(self, windows=tuple(window.fitted(ratio) for window in self.windows))

    def _track(self, values: Sequence[float]) -> Track:
        steps = zip(self.moves, pairwise(values), strict=True)
        moves = (Move(start, frames, after - before) for (start, frames), (before, after) in steps if after != before)
        return Track(values[0], tuple(moves))

    def _side(self, name: str) -> Track:
        return self._track([getattr(window, name) for window in self.windows])

    def _edge(self, size: int) -> Track:
        """Return the radius or the border. A slot as large as the frame has none."""
        whole = (0, 0, *self.frame)
        return self._track([0 if (item.x, item.y, item.w, item.h) == whole else size for item in self.windows])

    @property
    def is_moving(self) -> bool:
        return len(set(self.windows)) > 1

    @property
    def is_masked(self) -> bool:
        return self.is_moving or bool(self.radius)

    @property
    def outline(self) -> tuple[int, int, int, int]:
        """Return x, y, width and height of the part of the frame in which the slot ever is."""
        width, height = self.frame
        x = max(min(window.x for window in self.windows), 0)
        y = max(min(window.y for window in self.windows), 0)
        right = min(max(window.x + window.w for window in self.windows), width)
        bottom = min(max(window.y + window.h for window in self.windows), height)
        return x, y, right - x, bottom - y

    @property
    def _drawn_frames(self) -> list[int]:
        """Return the frames that need a new mask. Every mask stays until the next one."""
        moving = [range(start + 1, start + frames + 1) for start, frames in self.moves] if self.is_moving else []
        return sorted({0, *(frame for frames in moving for frame in frames)})

    def shape_at(self, frame: int, *, inside: bool = False) -> Rectangle:
        """Return the window at one frame, or only what its border leaves free."""
        x, y, w, h = (_rounded(self._side(name).at(frame)) for name in "xywh")
        border = _rounded(self._edge(self.border).at(frame)) if inside else 0
        radius = min(_rounded(self._edge(self.radius).at(frame)), min(w, h) // 2)
        return Rectangle(x + border, y + border, w - 2 * border, h - 2 * border, max(radius - border, 0))

    def _drawn(self, *, inside: bool) -> bytes:
        """Return one picture for every new place of the window in the outline."""
        left, top, *size = self.outline
        shapes = [self.shape_at(frame, inside=inside) for frame in self._drawn_frames]
        return b"".join(
            _mask((size[0], size[1]), shape._replace(x=shape.x - left, y=shape.y - top)) for shape in shapes
        )

    def masks(self, number: int) -> dict[str, bytes]:
        """Return the mask files of the slot. Each holds one PNG picture after the other."""
        wanted = {f"slot{number}.png": False} if self.is_masked else {}
        wanted |= {f"inside{number}.png": True} if self.border else {}
        return {name: self._drawn(inside=inside) for name, inside in wanted.items()}

    def _cut(self, name: str, fps: int) -> str:
        """Return the filters that cut the picture before them with a mask file."""
        frames = self._drawn_frames
        pauses = [(index, frames[index] - frames[index - 1] - 1) for index in range(1, len(frames))]
        late = "".join(f"+{pause}*gte(N,{index})" for index, pause in pauses if pause)
        times = f"settb=1/{fps},setpts='N{late}'"
        return (
            f"[{name}raw];movie={name}.png:f=png_pipe,format=gray,{times}[{name}mask];[{name}raw][{name}mask]alphamerge"
        )

    def _canvas(self, color: str, name: str, picture: str, place: str, fps: int) -> str:
        """Return the filters that put a stream on a plain picture as large as the outline."""
        width, height = self.outline[2:]
        plain = f"color=c={color}:s={width}x{height}:r={fps},format=rgb24[{name}]"
        return f"[{picture}];{plain};[{name}][{picture}]overlay={place}shortest=1:format=rgb"

    def filters(self, focus: tuple[float, float], fps: int, number: int) -> str:
        """Scale a clip over its window, bring its focus point as near to the aim as it can go, and cut the clip out.

        The clip of a moving slot is a pixel larger on each side, because ffmpeg rounds its place in its own way.
        """
        spare = int(self.is_moving)
        x, y, w, h, aim = (self._side(name).expression(fps) for name in ("x", "y", "w", "h", "aim"))
        wide, high = f"round({w})+{2 * spare}", f"round({h})+{2 * spare}"
        size = f"w='max({wide},round(({high})*dar))':h='max({high},round(({wide})/dar))'"
        left, top, *_ = self.outline
        place = (
            f"x='round(min(max({x}+{w}/2-{focus[0]:g}*w,{x}+{w}+{spare}-w),{x}-{spare}))-{left}'"
            f":y='round(min(max({aim}-{focus[1]:g}*h,{y}+{h}+{spare}-h),{y}-{spare}))-{top}':"
        )
        scale = f"scale={size}:eval=frame:flags={SCALE_FLAGS}"
        graph = scale + self._canvas("black", f"canvas{number}", f"picture{number}", place, fps)
        if self.border:
            graph += self._cut(f"inside{number}", fps)
            graph += self._canvas(f"0x{self.border_color[1:]}", f"edge{number}", f"inner{number}", "", fps)
        return graph + self._cut(f"slot{number}", fps) if self.is_masked else graph


def slot_views(
    layout: SlotLayout, stages: Sequence[Stage], frame: tuple[int, int], first: int, fps: int
) -> list[SlotView]:
    """Return the way of every slot. A move of 0 seconds becomes a jump between two frames."""
    starts = [(first_frame(stage.start, fps) - first, round(stage.move_s * fps)) for stage in stages[1:]]
    moves = tuple((start, frames) if frames else (start - 1, 1) for start, frames in starts)
    return [
        SlotView(windows, moves, frame, layout.radius, layout.border, layout.border_color)
        for windows in zip(*(stage.windows for stage in stages), strict=True)
    ]
