"""Black bars that are part of the picture of a video, as after a letterboxed export."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from reelskit.delivery.video_input import video_input
from reelskit.standards import BARS_BLACK_LEVEL, BARS_SAMPLE_FPS, MIN_BARS_PX

type Area = tuple[int, int, int, int]


def inside_bars(file: Path, size: tuple[int, int]) -> Area | None:
    """Return x, y, width and height of the picture inside the bars, or None for a picture without bars.

    The area holds everything that is brighter than black at any sampled moment, so a dark scene cannot narrow it.
    """
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg was not found in PATH")
    detect = f"fps={BARS_SAMPLE_FPS},cropdetect=limit={BARS_BLACK_LEVEL / 255:.4f}:round=2:reset=0"
    command = ["ffmpeg", "-hide_banner", *video_input(file), "-map", "0:V:0", "-vf", detect, "-f", "null", "-"]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    if result.returncode != 0:
        raise ValueError(f"cannot read {file.name}, it is damaged, not fully copied or not a video")
    found = re.findall(r"crop=(\d+):(\d+):(\d+):(\d+)", result.stderr)
    if not found:
        raise ValueError(f"cannot find the picture of {file.name}, it is black or shorter than a second")
    width, height, x, y = map(int, found[-1])
    edges = (x, y, size[0] - x - width, size[1] - y - height)
    return (x, y, width, height) if max(edges) >= MIN_BARS_PX else None
