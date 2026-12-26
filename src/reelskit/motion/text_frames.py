"""Photographs moments of an animated film together with the place, the size and the colors of their texts."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from reelskit.delivery.profiles import Size
from reelskit.delivery.text_frame import DARK, LIGHT, ShownText, TextFrame
from reelskit.motion import safe_area
from reelskit.motion.camera import Camera
from reelskit.motion.render import study
from reelskit.motion.safe_area import TextBox
from reelskit.motion.spec import MotionSpec
from reelskit.standards import BOLD_WEIGHT, VISIBLE_OPACITY

LETTER_COLOR = Path(__file__).with_name("letter_color.js")


def shown_text(box: TextBox) -> ShownText:
    return ShownText(
        text=box.text,
        left=box.left,
        top=box.top,
        right=box.right,
        bottom=box.bottom,
        size=box.size,
        bold=box.weight >= BOLD_WEIGHT,
    )


def _photograph(camera: Camera, time: float, folder: Path, size: tuple[int, int]) -> TextFrame:
    """Take the picture, and two more with other letters when the page has text at this moment."""
    folder.mkdir(parents=True)
    script = LETTER_COLOR.read_text(encoding="utf-8")

    def shoot(name: str) -> Path:
        file = folder / f"{name}.png"
        file.write_bytes(camera.photograph(time))
        return file

    picture = shoot("picture")
    boxes = camera.ask(time, safe_area.SCRIPT.read_text(encoding="utf-8"), VISIBLE_OPACITY)["boxes"]
    if not boxes:
        return TextFrame(picture, picture, picture, *size)
    camera.ask(time, script, DARK)
    dark = shoot("dark")
    camera.ask(time, script, LIGHT)
    light = shoot("light")
    camera.ask(time, script, "")
    return TextFrame(picture, dark, light, *size, tuple(shown_text(TextBox(**box)) for box in boxes))


def text_frames(spec: MotionSpec, root: Path, times: Sequence[float], folder: Path, size: Size) -> list[TextFrame]:
    """Photograph moments of the film at the output size, without motion blur."""
    layout = spec.width, spec.height
    return study(
        spec,
        root,
        times,
        size,
        lambda camera: [_photograph(camera, time, folder / str(index), layout) for index, time in enumerate(times)],
    )
