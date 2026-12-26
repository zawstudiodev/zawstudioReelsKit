"""Finds the faces in a part of a video with YuNet, a small model that OpenCV runs on the processor.

Requires the ``faces`` extra. The model is a file that the author downloads, the kit never does it.
"""

from __future__ import annotations

import re
import subprocess
import tempfile
from collections.abc import Callable, Iterator
from math import ceil
from pathlib import Path

from reelskit import progress
from reelskit.delivery.video_input import video_input
from reelskit.film.clips import Source, opened_at
from reelskit.motion.render import packages_fix
from reelskit.project.people import Face, Look
from reelskit.project.workspace import WORK

MODEL = WORK / "models" / "face_detection_yunet_2026may.onnx"
MODEL_PAGE = "https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet"
RATE = 10
LONG_SIDE = 640
MIN_SCORE = 0.8
CUT_THRESHOLD = 6
CUTS_FILE = "cuts.txt"
CUT_KEY = "lavfi.scd.time"
MICROSECONDS = 1_000_000
_CUT = re.compile(rf"^frame:\d+\s+pts:(-?\d+).*\n{re.escape(CUT_KEY)}=", re.MULTILINE)


type Finder = Callable[[bytes, tuple[int, int]], tuple[Face, ...]]


def _no_model(model: Path) -> str:
    advice = f"download face_detection_yunet_2026may.onnx from {MODEL_PAGE}"
    return f"{advice} and save it as {model}" if model == MODEL else advice


def face_finder(model: Path) -> Finder:
    """Load the model. OpenCV gets its content, because it cannot open every path on Windows."""
    try:
        import cv2
        import numpy as np
    except ImportError:
        raise RuntimeError(f"missing package: opencv-python. Run: {packages_fix('faces')}") from None
    if not model.is_file():
        raise FileNotFoundError(f"no such model: {model}, {_no_model(model)}")
    cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
    content, nothing = np.frombuffer(model.read_bytes(), np.uint8), np.empty(0, np.uint8)
    try:
        detector = cv2.FaceDetectorYN.create("onnx", content, nothing, (LONG_SIDE, LONG_SIDE), MIN_SCORE)
    except cv2.error:
        raise ValueError(f"not a model for faces: {model}, {_no_model(model)}") from None

    def find(picture: bytes, size: tuple[int, int]) -> tuple[Face, ...]:
        width, height = size
        detector.setInputSize(size)
        _, rows = detector.detect(np.frombuffer(picture, np.uint8).reshape(height, width, 3))
        return () if rows is None else tuple(_face(row[:4].tolist(), size) for row in rows)

    return find


def _face(box: list[float], size: tuple[int, int]) -> Face:
    """Turn a box in pixels into shares. The middle of a face at the edge can be outside of the picture."""
    (left, top, wide, high), (width, height) = box, size
    x, y = (left + wide / 2) / width, (top + high / 2) / height
    return Face(min(max(x, 0), 1), min(max(y, 0), 1), high / height)


def _small_size(shape: float) -> tuple[int, int]:
    """Return an even size with this shape whose longer side is ``LONG_SIDE``."""
    width, height = min(LONG_SIDE, LONG_SIDE * shape), min(LONG_SIDE, LONG_SIDE / shape)
    return max(2 * round(width / 2), 2), max(2 * round(height / 2), 2)


def _pictures(command: list[str], folder: Path, size: int) -> Iterator[bytes]:
    """Run ffmpeg and give its raw pictures while it works. A reader that stops early also stops ffmpeg."""
    with subprocess.Popen(command, cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
        try:
            while process.stdout is not None and len(picture := process.stdout.read(size)) == size:
                yield picture
        except BaseException:
            process.kill()
            raise


def look(source: Source, start: float, end: float, find: Finder) -> tuple[list[Look], list[float]]:
    """Look for faces from ``start`` to ``end``. Returns what the video shows ``RATE`` times a second, and its cuts.

    All times are full milliseconds. A cut is not rounded down, because the picture before it could then belong to it.
    The threshold is lower than usual. It also finds a cut between two views of one room, and false cuts move no face.
    """
    width, height = size = _small_size(source.shape)
    opened, count = opened_at(start), ceil(round((end - start) * RATE, 6))
    filters = (
        f"settb=1/{MICROSECONDS},setpts=PTS{opened - start:+.6f}/TB,scale={width}:{height}",
        f"scdet=threshold={CUT_THRESHOLD},metadata=print:key={CUT_KEY}:file={CUTS_FILE}",
        f"fps={RATE}:start_time=0:round=up",
    )
    command = ["ffmpeg", "-nostdin", "-v", "error", "-noaccurate_seek", "-ss", f"{opened:.6f}"]
    command += [*video_input(source.file), "-map", "0:V:0", "-vf", ",".join(filters), "-frames:v", str(count)]
    command += ["-pix_fmt", "bgr24", "-f", "rawvideo", "-"]
    looks: list[Look] = []
    progress.start(f"faces in {source.file.name}", count)
    with tempfile.TemporaryDirectory(prefix="reelskit-faces-") as name:
        folder = Path(name)
        for number, picture in enumerate(_pictures(command, folder, width * height * 3)):
            looks.append(Look(round(start + number / RATE, 3), find(picture, size)))
            progress.advance()
        found = (folder / CUTS_FILE).read_text(encoding="utf-8") if (folder / CUTS_FILE).is_file() else ""
    if not looks:
        part = f"{source.file.name} from {start:g} to {end:g} s"
        raise ValueError(f"cannot read {part}, it is damaged, not fully copied or not a video")
    return looks, [round(start + ceil(int(time) / 1000) / 1000, 3) for time in _CUT.findall(found)]
