"""Pictures and stickers of a scene. Each one is scaled, rounded and turned once, before the film is drawn."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from math import ceil, cos, floor, radians, sin
from pathlib import Path

from reelskit.delivery.timing import first_frame
from reelskit.delivery.video_input import picture_input
from reelskit.film.picture import is_animated_webp, picture_size, scaled_height
from reelskit.film.spec import FilmSpec, Image, Scene

SHADOW_SIZE = 0.03
SHADOW_OPACITY = 0.4
BLUR_REACH = 4
SOFT_EDGE = 2


@dataclass(frozen=True, slots=True)
class Picture:
    """An image with its time in the film, its name in messages and its label in the filters."""

    image: Image
    name: str
    label: str
    start: float
    end: float

    @property
    def file(self) -> str:
        return f"{self.label}.png"

    def frames(self, fps: int) -> range:
        return range(first_frame(self.start, fps), first_frame(self.end, fps))


def scene_pictures(index: int, scene: Scene) -> list[Picture]:
    return [
        Picture(image, f"scene {index + 1}, image {number + 1}", f"image{index}_{number}", *scene.time_of(image))
        for number, image in enumerate(scene.images)
    ]


def _pictures(spec: FilmSpec) -> list[Picture]:
    return [picture for index, scene in enumerate(spec.scenes) for picture in scene_pictures(index, scene)]


def _bounds(image: Image, height: int) -> tuple[int, int, int, int]:
    """Return left, top, right and bottom of the turned picture. Round corners need less room, a shadow counts not."""
    corner = min(image.radius, image.w / 2, height / 2)
    wide, high = image.w / 2 - corner, height / 2 - corner
    across, along = abs(cos(radians(image.rotate))), abs(sin(radians(image.rotate)))
    half_width, half_height = wide * across + high * along + corner, wide * along + high * across + corner
    x, y = image.x + image.w / 2, image.y + height / 2
    left, top = (floor(round(edge, 3)) for edge in (x - half_width, y - half_height))
    right, bottom = (ceil(round(edge, 3)) for edge in (x + half_width, y + half_height))
    return left, top, right, bottom


def _problem(image: Image, file: Path, frame: tuple[int, int]) -> str | None:
    if not file.is_file():
        return f"missing image file: {image.file} (put it in work/assets/photos)"
    size = picture_size(file)
    if size is None:
        return f"cannot read the size of {image.file}, save it as PNG, JPEG or WebP"
    if is_animated_webp(file):
        return f"cannot read the animation {image.file}, save it as PNG"
    left, top, right, bottom = _bounds(image, scaled_height(size, image.w))
    if min(left, top) >= 0 and right <= frame[0] and bottom <= frame[1]:
        return None
    place = f"it covers x {left} to {right} and y {top} to {bottom}, the frame is {frame[0]} x {frame[1]} px"
    return f"{image.file} leaves the frame: {place}"


def image_problems(spec: FilmSpec, root: Path) -> list[str]:
    found = {item.name: _problem(item.image, root / item.image.file, spec.size) for item in _pictures(spec)}
    return [f"{name}: {problem}" for name, problem in found.items() if problem]


def _shadow_fall(image: Image) -> int:
    return max(1, round(image.w * SHADOW_SIZE))


def _rise(image: Image) -> int:
    """Return how far a turned picture can reach above its place before the turn, whatever its height is."""
    return ceil(image.w * abs(sin(radians(image.rotate))) / 2)


def _round_corners(radius: int) -> str:
    """Fade out the pixels that are farther from the middle of their corner than the radius."""
    corner = f"min({radius},min(W,H)/2)"
    across, along = (f"max({corner}-{at}-0.5,{at}+0.5-{side}+{corner})" for at, side in (("X", "W"), ("Y", "H")))
    share = f"clip({corner}+0.5-hypot(max({across},0),max({along},0)),0,1)"
    planes = {"r": "r", "g": "g", "b": "b", "a": "alpha"}
    return "geq=" + ":".join(f"{name}='{value}(X,Y)*{share}'" for name, value in planes.items())


def _turn(image: Image) -> str:
    """Turn a picture that has a transparent edge, which keeps its sides smooth."""
    angle, edge = f"{radians(image.rotate):.6f}", 2 * SOFT_EDGE
    pad = f"pad=iw+{edge}:ih+{edge}:{SOFT_EDGE}:{SOFT_EDGE}:black@0"
    return f"{pad},rotate={angle}:ow=rotw({angle}):oh=ih+{2 * _rise(image)}:c=black@0"


def _shadow(image: Image) -> str:
    """Put a soft black copy under the picture. It falls down, also when the picture is turned."""
    fall = _shadow_fall(image)
    room = fall * BLUR_REACH
    copy = f"pad=iw+{2 * room}:ih+{2 * room}:{room}:{room + fall}:black@0"
    black = f"colorchannelmixer=rr=0:gg=0:bb=0:aa={SHADOW_OPACITY}"
    return f"split[top][copy];[copy]{copy},{black},gblur=sigma={fall}[low];[low][top]overlay={room}:{room}:format=gbrp"


def _filters(image: Image) -> str:
    """Return the look of a picture. Colors are multiplied by the opacity first, or hidden ones leak into the edges."""
    steps = ["format=gbrap16", "premultiply=inplace=1", f"scale={image.w}:-1", "format=gbrap"]
    if image.radius:
        steps.append(_round_corners(image.radius))
    if image.rotate:
        steps.append(_turn(image))
    steps.append("unpremultiply=inplace=1")
    if image.shadow:
        steps.append(_shadow(image))
    return ",".join(steps)


def prepare_images(spec: FilmSpec, root: Path, folder: Path) -> None:
    """Save every picture as it appears in the film. The copy with a plain name is safe for every file name."""
    for picture in _pictures(spec):
        source = root / picture.image.file
        shutil.copyfile(source, folder / "picture")
        command = ["ffmpeg", "-loglevel", "error", *picture_input(Path("picture"))]
        command += ["-filter_complex", _filters(picture.image), "-frames:v", "1", picture.file]
        result = subprocess.run(command, cwd=folder, stdin=subprocess.DEVNULL, capture_output=True, check=False)
        if result.returncode != 0 or not (folder / picture.file).is_file():
            raise ValueError(f"{picture.name}: cannot read the picture {source.name}, save it as PNG")


def image_sources(spec: FilmSpec) -> list[str]:
    return [f"movie={picture.file}[{picture.label}]" for picture in _pictures(spec)]


def image_layer(picture: Picture, enable: str) -> str:
    """Draw a prepared picture. Its file is larger than the picture when that is turned or has a shadow."""
    image = picture.image
    room = (_rise(image) + SOFT_EDGE if image.rotate else 0) + (_shadow_fall(image) * BLUR_REACH if image.shadow else 0)
    place = f"x={image.x}+{image.w}/2-w/2:y={image.y - room}"
    return f"[{picture.label}]overlay={place}:enable={enable}:format=rgb"
