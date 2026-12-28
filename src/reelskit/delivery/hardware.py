"""Encoders of the graphics card for H.264, each tried with a short clip before a film depends on it."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import replace
from functools import cache

from reelskit.delivery.encoding import video_arguments, video_filter
from reelskit.delivery.profiles import QUALITIES, SIZES, Quality

HARDWARE = {"nvenc": "h264_nvenc", "qsv": "h264_qsv", "amf": "h264_amf", "videotoolbox": "h264_videotoolbox"}
CHOICES = ("auto", "cpu", *HARDWARE)
PROBE_TIMEOUT_S = 30
AUTO_QUALITY = "draft"
ONLY_ON_REQUEST = {"videotoolbox"}
"""Encoders that ``auto`` leaves alone, because the same film does not come out the same every time."""


@cache
def works(kind: str) -> bool:
    """Encode a few frames with the settings of a draft. A listed encoder can still miss its card or driver."""
    if shutil.which("ffmpeg") is None:
        return False
    quality = replace(QUALITIES["draft"], encoder=HARDWARE[kind])
    command = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:size=720x1280:rate=30:duration=0.2"]
    command += ["-vf", video_filter(720, 1280), *video_arguments(30, SIZES["720p"], quality), "-f", "null", "-"]
    try:
        result = subprocess.run(command, capture_output=True, check=False, timeout=PROBE_TIMEOUT_S)
    except (OSError, subprocess.TimeoutExpired) as _:
        return False
    return result.returncode == 0


def working() -> list[str]:
    return [kind for kind in HARDWARE if works(kind)]


def choose_encoder(asked: str, quality: Quality, preview: bool = False) -> tuple[Quality, str]:
    """Return the quality with the chosen encoder, and a note when the graphics card cannot do what was asked.

    ``auto`` uses a card only for a whole draft, because libx264 gives a better picture at the same size
    and a preview is too short to gain time.
    """
    if asked == "cpu" or (asked == "auto" and (preview or quality.name != AUTO_QUALITY)):
        return quality, ""
    if quality.codec != "h264":
        note = "" if asked == "auto" else f"{asked} is used only for h264, so the processor encodes {quality.codec}"
        return quality, note
    if asked == "auto":
        found = next((kind for kind in working() if kind not in ONLY_ON_REQUEST), None)
        return (quality if found is None else replace(quality, encoder=HARDWARE[found])), ""
    if not works(asked):
        return quality, f"the encoder {asked} does not work on this computer, so the processor encodes the film"
    return replace(quality, encoder=HARDWARE[asked]), ""
