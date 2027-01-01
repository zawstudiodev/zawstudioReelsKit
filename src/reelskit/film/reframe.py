"""Find the person in a wide video and give the path that a narrow window takes to keep them in view."""

from __future__ import annotations

import importlib
import statistics
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from reelskit.delivery.video_input import video_input
from reelskit.film.clips import read_source, video_colors
from reelskit.motion.render import packages_fix
from reelskit.standards import (
    FOLLOW_DEAD_ZONE,
    FOLLOW_SAMPLE_FPS,
    FOLLOW_SAMPLE_WIDTH,
    FOLLOW_SMOOTH_S,
    FOLLOW_TOLERANCE,
    FOLLOW_TWO_PEOPLE_SHARE,
    MAX_FOLLOW_POINTS,
)

PERSONS = ("left", "right")
Box = tuple[float, float, float, float]
Detector = Callable[[bytes, int, int], Sequence[Box]]
Found = list[tuple[float, list[tuple[float, float]]]]


class TwoPeopleError(ValueError):
    """The clip shows more than one person and nobody said whom to follow."""


def face_detector() -> Detector:
    """Return the face detector that comes with OpenCV. It needs no download."""
    try:
        cv2: Any = importlib.import_module("cv2")
        numpy: Any = importlib.import_module("numpy")
    except ImportError:
        raise RuntimeError(f"missing package: opencv-python-headless. Run: {packages_fix('reframe')}") from None
    cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")

    def detect(pixels: bytes, width: int, height: int) -> list[Box]:
        picture = numpy.frombuffer(pixels, numpy.uint8).reshape(height, width)
        found = cascade.detectMultiScale(picture, scaleFactor=1.1, minNeighbors=5, minSize=(width // 20, width // 20))
        return [(float(x), float(y), float(w), float(h)) for x, y, w, h in found]

    return detect


def find_faces(file: Path, detector: Detector) -> Found:
    """Look at a few pictures of every second and return the centres of the faces in pixels of the video."""
    source = read_source(file)
    width, height = source.upright_size
    small = (FOLLOW_SAMPLE_WIDTH, round(height * FOLLOW_SAMPLE_WIDTH / width / 2) * 2)
    filters = [f"fps={FOLLOW_SAMPLE_FPS}", *video_colors(source), f"scale={small[0]}:{small[1]}", "format=gray"]
    command = ["ffmpeg", "-v", "error", *video_input(file), "-map", "0:V:0", "-vf", ",".join(filters)]
    command += ["-f", "rawvideo", "-"]
    result = subprocess.run(command, capture_output=True, check=False)
    if result.returncode != 0:
        raise ValueError(f"cannot read the pictures of {file.name}")
    size = small[0] * small[1]
    scale = (width / small[0], height / small[1])
    found: Found = []
    for number in range(len(result.stdout) // size):
        boxes = detector(result.stdout[number * size : (number + 1) * size], *small)
        centres = [((x + w / 2) * scale[0], (y + h / 2) * scale[1]) for x, y, w, h in _largest_first(boxes)]
        found.append((number / FOLLOW_SAMPLE_FPS, centres))
    return found


def _largest_first(boxes: Sequence[Box]) -> list[Box]:
    return sorted(boxes, key=lambda box: box[2] * box[3], reverse=True)


def subject(found: Found, width: int, person: str | None = None) -> list[tuple[float, float, float]]:
    """Return where the followed person is at every time that shows them: second, x and y."""
    seen = [(at, centres) for at, centres in found if centres]
    if not seen:
        raise ValueError("no face was found, write the path by hand")
    crowded = [centres for _, centres in seen if len(centres) > 1]
    if len(crowded) >= FOLLOW_TWO_PEOPLE_SHARE * len(seen) and person is None:
        raise TwoPeopleError("the clip shows two people or more, choose one with --person left or --person right")
    if person is None:
        return [(at, *centres[0]) for at, centres in seen]
    start = sorted(crowded[0] if crowded else seen[0][1])
    last = start[0 if person == "left" else -1]
    path: list[tuple[float, float, float]] = []
    for at, centres in seen:
        near = min(centres, key=lambda centre: abs(centre[0] - last[0]))
        if abs(near[0] - last[0]) <= width / 4:
            last = near
            path.append((at, *near))
    return path


def _simplified(path: Sequence[tuple[float, float]], tolerance: float) -> list[tuple[float, float]]:
    if len(path) < 3:
        return list(path)
    (start, first), (end, last) = path[0], path[-1]
    errors = [abs(x - (first + (last - first) * (at - start) / (end - start))) for at, x in path[1:-1]]
    worst = max(range(len(errors)), key=errors.__getitem__)
    if errors[worst] <= tolerance:
        return [path[0], path[-1]]
    split = worst + 1
    return _simplified(path[: split + 1], tolerance)[:-1] + _simplified(path[split:], tolerance)


def camera_path(seen: Sequence[tuple[float, float, float]], window: float) -> list[tuple[float, float, float]]:
    """Give the camera a calm path: still while the person stays near the middle of the window, else following.

    ``window`` is the width of the window in pixels of the video.
    """
    if not seen:
        raise ValueError("no face was found, write the path by hand")
    dead = window * FOLLOW_DEAD_ZONE
    camera = seen[0][1]
    held: list[tuple[float, float]] = []
    for at, x, _ in seen:
        camera = min(max(camera, x - dead), x + dead)
        held.append((at, camera))
    reach = FOLLOW_SMOOTH_S / 2
    mean = [(at, statistics.fmean(x for near, x in held if abs(near - at) <= reach)) for at, _ in held]
    smooth = [(at, min(max(value, x - dead), x + dead)) for (at, value), (_, x, _) in zip(mean, seen, strict=True)]
    tolerance = window * FOLLOW_TOLERANCE
    keys = _simplified(smooth, tolerance)
    while len(keys) > MAX_FOLLOW_POINTS:
        tolerance *= 1.5
        keys = _simplified(smooth, tolerance)
    y = round(statistics.median(y for _, _, y in seen))
    return [(round(at, 2), round(x), y) for at, x in keys]
