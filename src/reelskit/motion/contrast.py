"""Measures the contrast of every text that the page of an animated film shows."""

from __future__ import annotations

import math
import subprocess
from collections import defaultdict
from collections.abc import Sequence
from functools import partial
from itertools import groupby
from operator import attrgetter
from pathlib import Path

from reelskit import progress
from reelskit.delivery.contrast import BLACK, WHITE, Picture, Reading, Text, lowest, measure, needed_contrast, title
from reelskit.motion.camera import Camera, MotionError
from reelskit.motion.render import survey
from reelskit.motion.safe_area import SCRIPT, TextBox
from reelskit.motion.spec import MotionSpec
from reelskit.standards import CONTRAST_STEP_S, VISIBLE_OPACITY

PAINT = Path(__file__).with_name("letter_color.js")
PLATE = "plate or a shadow behind it"

type Seen = tuple[TextBox, Reading | None]


def _pixels(photos: Sequence[bytes]) -> bytes:
    command = ["ffmpeg", "-v", "error", "-f", "image2pipe", "-c:v", "png", "-i", "-"]
    command += ["-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    result = subprocess.run(command, input=b"".join(photos), capture_output=True, check=False)
    if result.returncode != 0:
        raise MotionError(f"ffmpeg failed: {result.stderr.decode('utf-8', 'replace')[-600:]}")
    return result.stdout


def _picture(camera: Camera, time: float, width: int) -> Picture:
    """Photograph a moment with its own, with white and with black letters."""
    script = PAINT.read_text(encoding="utf-8")
    photos: list[bytes] = []
    for color in ("", WHITE, BLACK):
        camera.ask(time, script, color)
        photos.append(camera.photograph(time))
    pixels = _pixels(photos)
    size = len(pixels) // len(photos)
    return Picture(width, *(pixels[start : start + size] for start in range(0, len(pixels), size)))


def _look(spec: MotionSpec, times: Sequence[float], camera: Camera) -> tuple[list[Seen], bool]:
    """Read every visible text at each moment. The flag says that the page has a part that no script can read."""
    script = SCRIPT.read_text(encoding="utf-8")
    seen: list[Seen] = []
    unread = False
    progress.start("contrast", len(times))
    for time in times:
        answer = camera.ask(time, script, VISIBLE_OPACITY)
        unread = unread or answer["unread"]
        if boxes := [TextBox(**box) for box in answer["boxes"]]:
            picture = _picture(camera, time, spec.width)
            for box in boxes:
                place = box.left, box.top, box.right, box.bottom
                seen.append((box, measure(picture, place, box.size, time)))
        progress.advance()
    return seen, unread


def _text(track: Sequence[tuple[TextBox, Reading]]) -> Text:
    """Join the readings of one text. The largest size that it reaches decides which contrast it needs."""
    readings = tuple(reading for _, reading in track)
    worst = lowest(readings)
    box = next(box for box, reading in track if reading is worst)
    largest = max((box for box, _ in track), key=attrgetter("size"))
    return Text(box.scene, box.text, needed_contrast(largest.size, bold=largest.bold), PLATE, readings)


def _texts(seen: Sequence[Seen]) -> list[Text]:
    """Give each text of an element its own readings. Those that change with every reading, as in a counter, share."""
    elements: dict[str, list[tuple[TextBox, Reading]]] = defaultdict(list)
    for box, reading in seen:
        if reading is not None:
            elements[box.element].append((box, reading))
    texts: list[Text] = []
    for track in elements.values():
        groups: dict[str, list[tuple[TextBox, Reading]]] = defaultdict(list)
        for text, run in groupby(track, key=lambda item: item[0].text):
            members = list(run)
            groups[text if len(members) > 1 else ""] += members
        texts += map(_text, groups.values())
    return sorted(texts, key=lambda text: text.readings[0].time)


def measure_texts(spec: MotionSpec, root: Path) -> tuple[list[Text], list[str], bool]:
    """Measure every text of the page. The second value names the texts that nobody can see.

    The third one says that the page has an iframe or a shadow root, which no script can read.
    """
    times = [round(index * CONTRAST_STEP_S, 3) for index in range(math.ceil(spec.duration / CONTRAST_STEP_S))]
    seen, unread = survey(spec, root, partial(_look, spec, times), times)
    readable = {box.element for box, reading in seen if reading is not None}
    unseen = {title(box.scene, box.text): None for box, _ in seen if box.element not in readable}
    return _texts(seen), list(unseen), unread
