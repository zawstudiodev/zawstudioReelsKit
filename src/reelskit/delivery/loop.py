"""Check whether a viewer notices the place where a repeated film goes from its last frame back to the first one."""

from __future__ import annotations

import math
import re
import shutil
import subprocess
from array import array
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from reelskit.delivery.encoding import video_arguments, video_filter
from reelskit.delivery.footage import UnusableClipError, probe
from reelskit.delivery.output import replacing
from reelskit.delivery.profiles import QUALITIES, SIZES
from reelskit.film.soundtrack import has_sound
from reelskit.standards import (
    LOOP_CLEAR_JUMP,
    LOOP_CLICK,
    LOOP_LEVEL_JUMP,
    LOOP_QUIET_STEP,
    LOOP_SMALL_JUMP,
    LOOP_STEADY_DB,
    LOOP_STILL_PERCENT,
)

SMOOTH = "smooth"
SMALL_JUMP = "small jump"
CLEAR_JUMP = "clear jump"
CLICK = "click at the join"
LEVEL_JUMP = "jump in loudness"
NO_SOUND = "none"

SIDE_S = 2
COMPARED_WIDTH = 180
RATE = 48000
CHANNELS = 2
FULL_SCALE = 32768
NEARBY = round(0.02 * RATE)
BLURRED = round(0.001 * RATE)
WINDOW = round(0.4 * RATE) * CHANNELS
WINDOW_STEP = WINDOW // 4
SILENCE_DB = -60.0
_CHANGE = re.compile(r"lavfi\.scd\.mafd=(\S+)")


@dataclass(frozen=True, slots=True)
class Loop:
    """A film with everything needed to cut out its join, and what a viewer notices there."""

    film: Path
    width: int
    height: int
    fps: float
    frames: int
    picture: str
    sound: str

    @property
    def smooth(self) -> bool:
        return self.picture == SMOOTH and self.sound in (SMOOTH, NO_SOUND)

    def __str__(self) -> str:
        return f"picture: {self.picture}, sound: {self.sound}"


def _side(frames: int, fps: float) -> int:
    """Count the frames on each side of the join. A shorter film stands there as a whole."""
    return min(frames, round(SIDE_S * fps))


def _length(frames: int, fps: float) -> int:
    """Count the samples that play during these frames."""
    return round(frames * RATE / fps)


def judge_picture(changes: Sequence[float], side: int) -> str:
    """Compare the last change, from the last frame to the first one, with the changes within ``side`` frames of it.

    Nine tenths of those changes are below the usual one, so a cut near the join does not hide a jump.
    """
    *inside, join = changes
    around = sorted([*inside[-side:], *inside[:side]])
    usual = around[len(around) * 9 // 10] if around else 0.0
    ratio = join / max(usual, LOOP_STILL_PERCENT)
    if ratio <= LOOP_SMALL_JUMP:
        return SMOOTH
    return SMALL_JUMP if ratio <= LOOP_CLEAR_JUMP else CLEAR_JUMP


def _steps(samples: Sequence[int]) -> list[int]:
    return [abs(after - before) for before, after in pairwise(samples)]


def _clicks(end: Sequence[int], start: Sequence[int]) -> bool:
    """Compare the step in the wave at the join with the largest one nearby.

    Compression changes the first and the last millisecond of a sound, so the steps in them are left out.
    """
    nearby = _steps(end[:-BLURRED]) + _steps(start[BLURRED:])
    return abs(start[0] - end[-1]) > LOOP_CLICK * max([*nearby, LOOP_QUIET_STEP * FULL_SCALE])


def _level(samples: array[int]) -> float:
    power = math.sumprod(samples, samples) / len(samples) / FULL_SCALE**2
    return max(10 * math.log10(power), SILENCE_DB) if power else SILENCE_DB


def _jumps_in_level(samples: array[int]) -> bool:
    """Compare the change in level at the join with the largest change in the same direction inside the film.

    A film with a drum hit at its start gets louder at the join, but it does so before every other hit too.
    """
    levels = [_level(samples[at : at + WINDOW]) for at in range(0, len(samples) - WINDOW + 1, WINDOW_STEP)]
    changes = [after - before for before, after in zip(levels, levels[WINDOW // WINDOW_STEP :], strict=False)]
    join = _level(samples[:WINDOW]) - _level(samples[-WINDOW:])
    usual = max((abs(change) for change in changes if change * join > 0), default=0.0)
    return abs(join) > LOOP_LEVEL_JUMP * max(usual, LOOP_STEADY_DB)


def judge_sound(samples: array[int]) -> str:
    """Judge the stereo sound of a whole film, with the left and the right sample in turn."""
    end, start = samples[-NEARBY * CHANNELS :], samples[: NEARBY * CHANNELS]
    clicks = any(_clicks(end[channel::CHANNELS], start[channel::CHANNELS]) for channel in range(CHANNELS))
    found = [name for name, heard in ((CLICK, clicks), (LEVEL_JUMP, _jumps_in_level(samples))) if heard]
    return " and ".join(found) or SMOOTH


def _ffmpeg(*arguments: str) -> bytes:
    command = ["ffmpeg", "-y", "-v", "error", *arguments]
    result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {result.stderr.decode('utf-8', 'replace')[-400:]}")
    return result.stdout


def _picture_changes(film: Path) -> list[float]:
    """Return how much each frame differs from the one before it, in percent, and at the end the first from the last."""
    graph = (
        f"[0:v:0]scale={COMPARED_WIDTH}:-2:flags=area,format=rgb24,split[film][copy];[copy]trim=end_frame=1[first];"
        "[film][first]concat,scdet=threshold=100,metadata=print:key=lavfi.scd.mafd:file=-[out]"
    )
    output = _ffmpeg(
        *("-i", str(film), "-filter_complex", graph, "-map", "[out]"), *("-fps_mode", "passthrough", "-f", "null", "-")
    )
    return [float(change) for change in _CHANGE.findall(output.decode())][1:]


def _sound_filter(length: int) -> str:
    """Make the sound exactly as long as the picture.

    An AAC stream ends with a full packet, so a decoder returns some samples that are not part of the film.
    """
    return f"aresample={RATE}:async=1:first_pts=0,apad=whole_len={length},atrim=end_sample={length}"


def _samples(film: Path, length: int) -> array[int]:
    output = _ffmpeg(
        *("-i", str(film), "-map", "0:a:0", "-af", _sound_filter(length)), *("-ac", str(CHANNELS), "-f", "s16le", "-")
    )
    return array("h", output)


def check(film: Path) -> Loop:
    """Compare the end of a film with its start."""
    if not film.is_file():
        raise FileNotFoundError(f"the file does not exist: {film}")
    if missing := [name for name in ("ffmpeg", "ffprobe") if shutil.which(name) is None]:
        raise RuntimeError(f"{' and '.join(missing)} not found in PATH. Install ffmpeg and try again.")
    try:
        clip = probe(film)
    except UnusableClipError as error:
        raise ValueError(f"cannot check {film.name}: {error}") from error
    changes = _picture_changes(film)
    frames = len(changes)
    picture = judge_picture(changes, _side(frames, clip.fps))
    sound = judge_sound(_samples(film, _length(frames, clip.fps))) if has_sound(film) else NO_SOUND
    return Loop(film, clip.width, clip.height, clip.fps, frames, picture, sound)


def _preview_graph(loop: Loop, fps: int) -> str:
    """Cut by frames and samples, because a time in seconds can lose or repeat a frame at the join."""
    side, length = _side(loop.frames, loop.fps), _length(loop.frames, loop.fps)
    part, whole = _length(side, loop.fps), _sound_filter(length)
    finish = video_filter(loop.width // 2 * 2, loop.height // 2 * 2)
    graph = [
        f"[0:v:0]trim=start_frame={loop.frames - side},setpts=PTS-STARTPTS[end]",
        f"[1:v:0]trim=end_frame={side},setpts=PTS-STARTPTS[start]",
        f"[end][start]concat,setpts=N/({fps}*TB),{finish}[picture]",
    ]
    if loop.sound != NO_SOUND:
        graph += [
            f"[0:a:0]{whole},atrim=start_sample={length - part},asetpts=PTS-STARTPTS[before]",
            f"[1:a:0]{whole},atrim=end_sample={part}[after]",
            "[before][after]concat=v=0:a=1[sound]",
        ]
    return ";".join(graph)


def save_preview(loop: Loop, out: Path) -> Path:
    """Save the last two seconds of the film followed by its first two seconds."""
    if out.resolve() == loop.film.resolve():
        raise ValueError(f"a preview cannot replace the film {loop.film}, choose another --out")
    fps = max(1, round(loop.fps))
    size = next((size for size in SIZES.values() if size.width >= loop.width), SIZES["4k"])
    maps = ["-map", "[picture]", *([] if loop.sound == NO_SOUND else ["-map", "[sound]"])]
    with replacing(out) as target:
        _ffmpeg(
            *("-i", str(loop.film), "-i", str(loop.film), "-filter_complex", _preview_graph(loop, fps), *maps),
            *video_arguments(fps, size, QUALITIES["draft"]),
            *("-c:a", "aac", "-b:a", "320k", "-ar", str(RATE), "-movflags", "+faststart", str(target)),
        )
    return out
