from __future__ import annotations

import re
import subprocess
from dataclasses import replace
from functools import cache
from pathlib import Path

from reelskit.delivery.output import replacing
from reelskit.delivery.profiles import Quality, Size
from reelskit.delivery.runner import require_ffmpeg, run_ffmpeg

KEYFRAME_INTERVAL_S = 2
COLOR_TAGS = "setparams=range=tv:colorspace=bt709:color_primaries=bt709:color_trc=bt709"


def _pixels(depth: int) -> str:
    return "yuv420p10le" if depth == 10 else "yuv420p"


def video_filter(width: int, height: int, scaling: str = "", depth: int = 8) -> str:
    """Resize, convert to limited range BT.709 and tag the frames, so that a hex color looks the same in every engine.

    The tags are set on the frames, because ffmpeg 8 ignores the encoder options for primaries and transfer.
    """
    flags = f":flags={scaling}" if scaling else ""
    return f"scale={width}:{height}:out_color_matrix=bt709:out_range=tv{flags},format={_pixels(depth)},{COLOR_TAGS}"


ENCODERS = {"h264": ("libx264",), "hevc": ("libx265",), "av1": ("libsvtav1", "libaom-av1")}
_CRF_SHIFT = {"h264": 0, "hevc": 4, "av1": 14}
_SPEEDS = {
    "libsvtav1": {"veryfast": "10", "slow": "6", "slower": "4"},
    "libaom-av1": {"veryfast": "8", "slow": "4", "slower": "3"},
}


@cache
def _available() -> frozenset[str]:
    command = ["ffmpeg", "-hide_banner", "-encoders"]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    return frozenset(re.findall(r"^ \S+ +([\w-]+) ", result.stdout, re.MULTILINE))


def require_encoder(codec: str) -> str:
    """Return the encoder of a codec, and stop before a long render when this build of ffmpeg has none."""
    require_ffmpeg()
    found = next((name for name in ENCODERS[codec] if name in _available()), None)
    if found is None:
        advice = "install a full build of ffmpeg or use --codec h264"
        raise RuntimeError(f"ffmpeg has no encoder {' or '.join(ENCODERS[codec])} for {codec}, {advice}")
    return found


def _hardware_arguments(encoder: str, level: str) -> list[str]:
    """Constant quality in the words of each encoder of a graphics card."""
    if encoder == "h264_nvenc":
        return ["-preset", "p4", "-rc", "vbr", "-cq", level, "-b:v", "0"]
    if encoder == "h264_qsv":
        return ["-preset", "veryfast", "-global_quality", level]
    if encoder == "h264_amf":
        return ["-rc", "cqp", "-qp_i", level, "-qp_p", level]
    return ["-q:v", "55"]


def _codec_arguments(quality: Quality, size: Size) -> list[str]:
    """Settings of one encoder. The same quality asks for another CRF number in each of them."""
    codec = quality.codec
    crf = str(quality.crf + _CRF_SHIFT[codec])
    if quality.encoder:
        return ["-c:v", quality.encoder, *_hardware_arguments(quality.encoder, crf)]
    if codec == "h264":
        return ["-c:v", "libx264", "-preset", quality.preset, "-crf", crf]
    encoder = require_encoder(codec)
    if codec == "hevc":
        tags = ["-tag:v", "hvc1", "-x265-params", "open-gop=0:log-level=error"]
        return ["-c:v", encoder, "-preset", quality.preset, "-crf", crf, *tags]
    speed = _SPEEDS[encoder][quality.preset]
    if encoder == "libsvtav1":
        return ["-c:v", encoder, "-preset", speed, "-crf", crf]
    return ["-c:v", encoder, "-cpu-used", speed, "-row-mt", "1", "-crf", crf, "-b:v", f"{size.peak_mbps}M"]


def bitrate_arguments(quality: Quality, bitrate: int) -> tuple[list[str], bool]:
    """Settings of the encoder of a codec for a video bitrate, and whether it can learn the film in a first pass."""
    codec = quality.codec
    rate = ["-b:v", str(bitrate)]
    if codec == "h264":
        return ["-c:v", "libx264", "-preset", quality.preset, *rate], True
    encoder = require_encoder(codec)
    if codec == "hevc":
        tags = ["-tag:v", "hvc1", "-x265-params", "open-gop=0:log-level=error"]
        return ["-c:v", encoder, "-preset", quality.preset, *rate, *tags], True
    speed = _SPEEDS[encoder][quality.preset]
    if encoder == "libsvtav1":
        return ["-c:v", encoder, "-preset", speed, *rate], False
    return ["-c:v", encoder, "-cpu-used", speed, "-row-mt", "1", *rate], True


def video_arguments(fps: float, size: Size, quality: Quality, buffer_s: float = 2) -> list[str]:
    """Encoder settings shared by all engines: a bitrate cap and closed two-second groups of pictures.

    ffmpeg reports a film without a single frame as an error, not as a success.
    """
    return [
        *("-abort_on", "empty_output"),
        *_codec_arguments(quality, size),
        *("-maxrate", f"{size.peak_mbps}M", "-bufsize", f"{size.peak_mbps * buffer_s:g}M"),
        *(
            "-pix_fmt",
            "nv12" if quality.encoder == "h264_qsv" else _pixels(quality.depth),
            "-g",
            str(round(fps * KEYFRAME_INTERVAL_S)),
            "-flags",
            "+cgop",
            "-r",
            str(fps),
        ),
    ]


def save_8_bit(film: Path, fps: float, size: Size, quality: Quality) -> Path:
    """Save an H.264 copy with 8 bits next to a 10-bit film, for the players that cannot show it."""
    out = film.with_name(f"{film.stem}.8bit{film.suffix}")
    plain = replace(quality, codec="h264", depth=8, encoder="")
    with replacing(out) as target:
        run_ffmpeg(
            *("-i", film, "-map", "0:v:0", "-map", "0:a?", "-vf", f"format=yuv420p,{COLOR_TAGS}"),
            *video_arguments(fps, size, plain),
            *("-c:a", "copy", "-movflags", "+faststart", target),
        )
    return out
