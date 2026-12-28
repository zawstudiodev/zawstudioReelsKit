"""Pictures and stickers of a scene: their filter chains and their room in the frame."""

from __future__ import annotations

from math import cos, radians, sin
from typing import TYPE_CHECKING

from reelskit.delivery.timing import first_frame

if TYPE_CHECKING:
    from reelskit.film.scene import Image, Scene

SMOOTH_EDGE = 2


def copy_name(scene: int, number: int) -> str:
    """Name the copy of a picture in the render directory after its scene and its place in the list."""
    return f"picture{scene}_{number}.png"


def size(image: Image, picture: tuple[int, int] | None, height: int | None) -> tuple[float, float]:
    """Return the width and height that the turned picture takes. An unknown height counts as one pixel."""
    angle = radians(image.rotate)
    tall = height if height is not None and picture is not None else 1
    across = abs(image.w * cos(angle)) + abs(tall * sin(angle))
    down = abs(image.w * sin(angle)) + abs(tall * cos(angle))
    return across, down


def chains(scene: int, images: tuple[Image, ...]) -> list[str]:
    """Return the chains that read, shape and turn each picture of a scene. Each is one frame, held by ``overlay``."""
    found: list[str] = []
    for number, image in enumerate(images):
        label = f"pic{scene}_{number}"
        steps = [f"movie={copy_name(scene, number)}", "format=rgba", f"scale={image.w}:-1", "format=rgba"]
        if image.radius:
            steps.append(_rounded(image.radius))
        chain = ",".join(steps)
        if image.shadow is None:
            found.append(f"{chain}{_turned(image.rotate)}[{label}]")
            continue
        shadow = image.shadow
        red, green, blue = bytes.fromhex(shadow.color[1:7])
        paint = f"lutrgb=r={red}:g={green}:b={blue}:a=val*{shadow.opacity:g}"
        found.append(f"{chain},split[{label}a][{label}b]")
        found.append(f"[{label}a]{paint}{_turned(image.rotate)}[{label}s]")
        found.append(f"[{label}b]{_turned(image.rotate).removeprefix(',') or 'copy'}[{label}]")
    return found


def layers(scene: int, shown: Scene, fps: int, hold: int | None) -> list[str]:
    """Return the filters that paint the pictures of a scene, each in its own frames, its shadow first."""
    found: list[str] = []
    for number, image in enumerate(shown.images):
        start = shown.start if image.start is None else image.start
        end = shown.end if image.end is None else image.end
        stop = first_frame(end, fps)
        if end >= shown.end:
            stop = max(stop, hold or 0)
        enable = f"gte(n\\,{first_frame(start, fps)})*lt(n\\,{stop})"
        if image.shadow is not None:
            found.append(f"[pic{scene}_{number}s]{_overlay(image, image.shadow.x, image.shadow.y)}:enable={enable}")
        found.append(f"[pic{scene}_{number}]{_overlay(image, 0, 0)}:enable={enable}")
    return found


def _overlay(image: Image, right: int, down: int) -> str:
    """Keep the center of a turned picture where the center of the straight one is."""
    x, y = str(image.x + right), str(image.y + down)
    if image.rotate:
        x = f"{x}+{image.w / 2:g}-overlay_w/2"
        y = f"{y}+{_height(image)}/2-overlay_h/2"
    return f"overlay=x={x}:y={y}:format=rgb"


def _height(image: Image) -> str:
    """Work out the straight height of a turned picture from its turned size, which is all that ``overlay`` knows."""
    angle = radians(image.rotate)
    wide, across, along = image.w + 2 * SMOOTH_EDGE, abs(cos(angle)), abs(sin(angle))
    if across >= along:
        tall = f"(overlay_h-{wide * along:.3f})/{across:.6f}"
    else:
        tall = f"(overlay_w-{wide * across:.3f})/{along:.6f}"
    return f"({tall}-{2 * SMOOTH_EDGE})"


def _rounded(radius: int) -> str:
    round_to = f"min({radius}\\,min(W\\,H)/2)"
    across = f"max(max({round_to}-X-0.5\\,X+0.5-W+{round_to})\\,0)"
    down = f"max(max({round_to}-Y-0.5\\,Y+0.5-H+{round_to})\\,0)"
    cover = f"clip({round_to}+0.5-hypot({across}\\,{down})\\,0\\,1)"
    colors = "r=r(X\\,Y):g=g(X\\,Y):b=b(X\\,Y)"
    return f"geq={colors}:a=alpha(X\\,Y)*{cover}"


def _turned(degrees: float) -> str:
    """Turn around the center. A clear edge is added first, so the edges of the turned picture stay smooth."""
    if not degrees:
        return ""
    angle = f"{degrees:g}*PI/180"
    edge = f"pad=iw+{2 * SMOOTH_EDGE}:ih+{2 * SMOOTH_EDGE}:{SMOOTH_EDGE}:{SMOOTH_EDGE}:color=black@0"
    return f",{edge},rotate=a={angle}:ow=rotw({angle}):oh=roth({angle}):c=black@0"
