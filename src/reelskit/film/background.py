"""Backgrounds of a text film that are more than one color: a gradient, a picture or a video clip."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from reelskit.film.effects import is_hex_color

FILM = -1
CLEAR = "#000000"
ZOOM = 0.08
TURN = 0.006


@dataclass(frozen=True, slots=True)
class Background:
    """One of ``gradient``, two colors from the top down, ``picture`` or ``clip``.

    ``move`` turns a gradient or slowly zooms into a picture. ``dim`` darkens the background, 1 is black.
    """

    gradient: tuple[str, str] | None = None
    picture: str | None = None
    clip: str | None = None
    from_s: float = 0
    move: bool = False
    dim: float = 0

    def __post_init__(self) -> None:
        if sum(value is not None for value in (self.gradient, self.picture, self.clip)) != 1:
            raise ValueError("a background needs one of gradient, picture and clip, write a single color as a text")
        if wrong := [color for color in self.gradient or () if not is_hex_color(color)]:
            raise ValueError(f"invalid gradient color: {wrong[0]}")
        if not 0 <= self.dim <= 1:
            raise ValueError("dim must be from 0 (as it is) to 1 (black)")
        if self.from_s < 0 or (self.from_s and self.clip is None):
            raise ValueError("from_s is the start inside a clip, 0 or more")
        if self.move and self.clip is not None:
            raise ValueError("move is for a gradient or a picture, a clip moves on its own")

    @property
    def file(self) -> str | None:
        return self.picture or self.clip


def picture_name(number: int) -> str:
    """Name the copy of a background picture in the render directory after its scene."""
    return "bg.png" if number == FILM else f"bg{number}.png"


def source(look: Background, number: int, size: tuple[int, int], fps: int, frames: range) -> str:
    """Return the chain that draws a gradient or a picture for the whole film, without its output label."""
    width, height = size
    still = f"loop=loop=-1:size=1,settb=1/{fps},setpts=N"
    if look.gradient is not None:
        top, bottom = look.gradient
        drawn = f"gradients=s={width}x{height}:r={fps}:c0={top}:c1={bottom}:x0=0:y0=0:x1=0:y1={height - 1}"
        return f"{drawn}:speed={TURN},format=rgb24" if look.move else f"{drawn},format=rgb24,{still}"
    cover = f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=bicubic+accurate_rnd+full_chroma_int"
    chain = f"movie={picture_name(number)},{cover},crop={width}:{height},format=rgb24,{still}"
    if not look.move:
        return chain
    done = f"{ZOOM / 2:g}*clip((in-{frames.start})/{max(len(frames), 1)}\\,0\\,1)"
    left, top, right, bottom = f"W*{done}", f"H*{done}", f"W*(1-{done})", f"H*(1-{done})"
    corners = f"x0={left}:y0={top}:x1={right}:y1={top}:x2={left}:y2={bottom}:x3={right}:y3={bottom}"
    zoom = f"perspective={corners}:interpolation=cubic:sense=source:eval=frame"
    return f"{chain},format=gbrp,{zoom},format=rgb24"


def layers(look: str | Background, label: str, enable: str) -> Iterator[str]:
    """Return the filters that paint a background over the canvas in the frames of ``enable``.

    ``label`` is the finished picture of a gradient, an image or a clip.
    """
    whole = f"drawbox=x=0:y=0:w=iw:h=ih:t=fill:enable={enable}"
    if isinstance(look, str):
        yield f"{whole}:color=0x{look.removeprefix('#')}"
        return
    end = "eof_action=repeat" if look.clip else "shortest=1"
    yield f"[{label}]overlay=x=0:y=0:{end}:format=rgb:enable={enable}"
    if look.dim:
        yield f"{whole}:color=black@{look.dim:g}"
