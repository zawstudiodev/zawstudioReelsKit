"""Encodes a finished film again with its codec, so that the file fits in a size limit."""

from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from reelskit.delivery.encoding import COLOR_TAGS, KEYFRAME_INTERVAL_S, bitrate_arguments
from reelskit.delivery.output import replacing
from reelskit.delivery.profiles import SIZES, Quality
from reelskit.delivery.runner import run_ffmpeg
from reelskit.standards import (
    MIN_BITS_PER_PIXEL,
    MIN_FIT_SOUND_KBPS,
    MIN_FIT_VIDEO_KBPS,
    SIZE_FIT_MARGIN,
    SIZE_FIT_PASSES,
    SIZE_FIT_USE,
)

_UNITS = {"KB": 10**3, "MB": 10**6, "GB": 10**9}
SOUND_SHARE = 0.25


@dataclass(frozen=True, slots=True)
class Film:
    duration: float
    width: int
    height: int
    fps: float
    sound_bps: int | None


@dataclass(frozen=True, slots=True)
class Fit:
    """What happened. ``video_bps`` is 0 when the film was not encoded again."""

    size: int
    video_bps: int
    sound_bps: int
    film: Film


def parse_size(text: str) -> int:
    """Return the bytes of a size such as ``25MB``. A megabyte is a million bytes, as upload forms count at least."""
    found = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([KMG]B?)\s*", text, re.IGNORECASE)
    if found is None:
        raise ValueError(f"'{text}' is not a size such as 25MB")
    unit = found[2].upper()
    size = round(float(found[1]) * _UNITS[unit if unit.endswith("B") else f"{unit}B"])
    if size <= 0:
        raise ValueError(f"'{text}' is not a size such as 25MB")
    return size


def size_text(size: float) -> str:
    return f"{size / 1e6:.1f} MB"


def read_film(file: Path) -> Film:
    if shutil.which("ffprobe") is None:
        raise RuntimeError("ffprobe was not found in PATH. Install ffmpeg and try again.")
    command = ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream", "-of", "json", str(file)]
    result = subprocess.run(command, capture_output=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {result.stderr.decode('utf-8', 'replace').strip()[-600:]}")
    data = json.loads(result.stdout)
    video = next(stream for stream in data["streams"] if stream["codec_type"] == "video")
    sound = next((stream for stream in data["streams"] if stream["codec_type"] == "audio"), None)
    top, bottom = map(int, video["avg_frame_rate"].split("/"))
    return Film(
        float(data["format"]["duration"]),
        video["width"],
        video["height"],
        top / bottom,
        None if sound is None else int(sound.get("bit_rate", MIN_FIT_SOUND_KBPS * 1000)),
    )


def _sound_budget(film: Film, limit: int) -> int:
    """Keep the sound as it is, unless it would take a large part of the limit."""
    if film.sound_bps is None:
        return 0
    if film.sound_bps * film.duration / 8 <= limit * SOUND_SHARE:
        return film.sound_bps
    return min(film.sound_bps, MIN_FIT_SOUND_KBPS * 1000)


def _video_budget(film: Film, limit: int) -> int:
    return math.floor(limit * SIZE_FIT_MARGIN * 8 / film.duration - _sound_budget(film, limit))


def clear_bitrate(width: int, height: int, fps: float) -> int:
    """Return the video bitrate under which a picture gets clearly worse."""
    return round(MIN_BITS_PER_PIXEL * width * height * fps)


def advice(film: Film, limit: int) -> str:
    """Say what would keep the picture good: a larger limit, a shorter film or a smaller size. Empty when it is."""
    floor = clear_bitrate(film.width, film.height, film.fps)
    video = _video_budget(film, limit)
    if video >= floor:
        return ""
    sound = _sound_budget(film, limit)
    needed = math.ceil((floor + sound) * film.duration / 8 / SIZE_FIT_MARGIN / 1e6)
    longest = math.floor(limit * SIZE_FIT_MARGIN * 8 / (floor + sound))
    choices = [f"use --max-size {needed}MB", f"make the film at most {longest} s long"]
    small = SIZES["720p"]
    if min(film.width, film.height) > min(small.width, small.height):
        scale = min(small.width, small.height) / min(film.width, film.height)
        if video >= clear_bitrate(round(film.width * scale), round(film.height * scale), film.fps):
            choices.append("render with --size 720p")
    return (
        f"the picture gets clearly worse at this limit, {video / 1e6:.1f} Mbps where it needs about "
        f"{floor / 1e6:.1f} Mbps: {', or '.join(choices)}"
    )


def _encode(source: Path, out: Path, film: Film, quality: Quality, video: int, sound: int) -> None:
    encoder, two_passes = bitrate_arguments(quality, video)
    common: list[str | Path] = [
        *("-i", source, "-map", "0:v:0", "-vf", COLOR_TAGS),
        *(*encoder, "-pix_fmt", "yuv420p"),
        *("-g", str(round(film.fps * KEYFRAME_INTERVAL_S)), "-flags", "+cgop"),
    ]
    second: list[str | Path] = []
    if two_passes:
        common += ["-passlogfile", out.with_name("passes")]
        run_ffmpeg(*common, "-pass", "1", "-an", "-f", "null", "-")
        second = ["-pass", "2"]
    audio = ["-c:a", "copy"] if sound == film.sound_bps else ["-c:a", "aac", "-b:a", str(sound), "-ar", "48000"]
    audio = [] if film.sound_bps is None else ["-map", "0:a:0", *audio]
    run_ffmpeg(*common, *second, *audio, "-movflags", "+faststart", out)


def fit(file: Path, limit: int, quality: Quality) -> Fit:
    """Encode ``file`` again when it is larger than ``limit`` bytes. The file is replaced only by one that fits."""
    film = read_film(file)
    size = file.stat().st_size
    if size <= limit:
        return Fit(size, 0, film.sound_bps or 0, film)
    sound = _sound_budget(film, limit)
    video = _video_budget(film, limit)
    if video < MIN_FIT_VIDEO_KBPS * 1000:
        longest = math.floor(limit * SIZE_FIT_MARGIN * 8 / (MIN_FIT_VIDEO_KBPS * 1000 + sound))
        raise ValueError(
            f"the film does not fit in {size_text(limit)}: at this limit it can last {longest} s at most, "
            f"it lasts {film.duration:.0f} s"
        )
    with replacing(file) as best:
        attempt = best.with_name(f"attempt{file.suffix}")
        kept: tuple[int, int] | None = None
        for _ in range(SIZE_FIT_PASSES):
            _encode(file, attempt, film, quality, video, sound)
            made = attempt.stat().st_size
            if made <= limit and (kept is None or made > kept[0]):
                attempt.replace(best)
                kept = made, video
            if limit * SIZE_FIT_USE <= made <= limit:
                break
            video = max(round(video * limit * SIZE_FIT_MARGIN / made), MIN_FIT_VIDEO_KBPS * 1000)
        if kept is None:
            raise ValueError(f"the film could not be encoded under {size_text(limit)}, try a larger --max-size")
    return Fit(kept[0], kept[1], sound, film)
