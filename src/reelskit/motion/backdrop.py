"""Finds a solid background of a film page, which would cover everything behind a transparent film."""

from __future__ import annotations

from reelskit.motion.camera import Camera
from reelskit.motion.spec import MotionSpec
from reelskit.standards import CLEAR_CHECK_MOMENTS

STEP_S = 0.25
PAINTED = "a canvas, a picture or a pseudo-element"
_PNG_COLOR_TYPE = 25
_PNG_RGB = 2

SOLID_SCRIPT = """() => {
  const paint = Object.assign(document.createElement('canvas'), {width: 1, height: 1})
    .getContext('2d', {willReadFrequently: true});
  const solid = (color) => {
    paint.clearRect(0, 0, 1, 1);
    paint.fillStyle = 'transparent';
    paint.fillStyle = color;
    paint.fillRect(0, 0, 1, 1);
    return paint.getImageData(0, 0, 1, 1).data[3] === 255;
  };
  const gradient = (image) => image.includes('gradient(') && !/transparent|rgba\\(| \\/ /.test(image);
  const covers = (element) => {
    if (element === document.documentElement || element === document.body) return true;
    const box = element.getBoundingClientRect();
    return box.left <= 0.5 && box.top <= 0.5 && box.right >= innerWidth - 0.5 && box.bottom >= innerHeight - 0.5;
  };
  const opacity = (element) => {
    let value = 1;
    for (let node = element; node; node = node.parentElement) value *= Number(getComputedStyle(node).opacity);
    return value;
  };
  for (const element of document.querySelectorAll('*')) {
    if (element !== document.documentElement && element !== document.body && !element.checkVisibility({
      visibilityProperty: true})) continue;
    const style = getComputedStyle(element);
    if (!(solid(style.backgroundColor) || gradient(style.backgroundImage)) || !covers(element)) continue;
    if (opacity(element) < 1) continue;
    const id = element.id ? `#${element.id}` : '';
    const names = [...element.classList].map((name) => `.${name}`).join('');
    return `<${element.tagName.toLowerCase()}>${id || names ? ` (${element.tagName.toLowerCase()}${id}${names})` : ''}`;
  }
  return null;
}"""


def solid_background(camera: Camera, spec: MotionSpec) -> tuple[str, float] | None:
    """Return the first element that fills the whole frame with a solid background, and the second when it does."""
    step = max(round(STEP_S * spec.fps), 1)
    for frame in [*range(0, spec.frames, step), spec.frames - 1]:
        if name := camera.ask(frame / spec.fps, SOLID_SCRIPT):
            return str(name), frame / spec.fps
    return painted_background(camera, spec)


def is_opaque(png: bytes) -> bool:
    """Tell if a screenshot has no clear point. Chromium then saves it without an alpha channel."""
    return png[_PNG_COLOR_TYPE] == _PNG_RGB


def painted_background(camera: Camera, spec: MotionSpec) -> tuple[str, float] | None:
    """Find a background that no element names: every one of a few pictures of the film is opaque."""
    camera.clear_background()
    last = spec.frames - 1
    frames = sorted({round(last * number / (CLEAR_CHECK_MOMENTS - 1)) for number in range(CLEAR_CHECK_MOMENTS)})
    if all(is_opaque(camera.shoot(frame / spec.fps)) for frame in frames):
        return PAINTED, 0.0
    return None
