"""The filters of ffmpeg that a film can do without. Not every build has them."""

from __future__ import annotations

import subprocess
from collections.abc import Collection
from dataclasses import dataclass

CHECK_S = 20
ALLOWS = {
    "vidstabdetect": "steady shaky clips",
    "zscale": "use HDR clips and clips with wide colors",
    "libvmaf": "measure how much the encoder changed the picture",
    "libplacebo": "keep more detail in the highlights of HDR clips, with a Vulkan driver",
    "whisper": "write captions from a recording without a Python package",
}


@dataclass(frozen=True, slots=True)
class OptionalFilter:
    """``allows`` says what a person can do with it. A filter can be in the build and still not work here."""

    name: str
    in_build: bool
    ready: bool
    allows: str

    @property
    def state(self) -> str:
        return "ready" if self.ready else "missing"


def _placebo_starts() -> bool:
    """Convert one small picture, because ``libplacebo`` is in the list also without a driver that it can use."""
    picture = ["-f", "lavfi", "-i", "color=gray:size=64x64", "-frames:v", "1"]
    command = ["ffmpeg", "-v", "error", *picture, "-vf", "libplacebo", "-f", "null", "-"]
    try:
        return subprocess.run(command, capture_output=True, check=False, timeout=CHECK_S).returncode == 0
    except OSError, subprocess.TimeoutExpired:
        return False


def examine(available: Collection[str]) -> list[OptionalFilter]:
    """Say for each optional filter if it is ready. ``available`` are the names that ffmpeg lists."""
    found = []
    for name, allows in ALLOWS.items():
        in_build = name in available
        ready = in_build and (name != "libplacebo" or _placebo_starts())
        found.append(OptionalFilter(name, in_build, ready, allows))
    return found
