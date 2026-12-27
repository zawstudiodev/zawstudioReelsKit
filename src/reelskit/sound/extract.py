"""Save the sound of a film without its picture."""

from __future__ import annotations

import subprocess
from pathlib import Path

from reelskit.delivery.runner import require_ffmpeg, run_ffmpeg
from reelskit.delivery.video_input import sound_input
from reelskit.sound.loudness import NoSoundTrackError

FORMATS = ("wav", "m4a")
AAC_RATE = "192k"


def _codec_of(film: Path) -> str:
    """Return the codec of the first sound stream."""
    command = ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_name"]
    result = subprocess.run(
        [*command, "-of", "csv=p=0", *sound_input(film)], capture_output=True, text=True, errors="replace", check=False
    )
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {result.stderr.strip()[-600:]}")
    if not result.stdout.strip():
        raise NoSoundTrackError(f"the file has no sound track: {film.name}")
    return result.stdout.split()[0]


def _encoder(kind: str, codec: str) -> tuple[str, ...]:
    """AAC sound goes into M4A as it is, so it loses no quality a second time."""
    if kind == "wav":
        return ("-c:a", "pcm_s16le")
    return ("-c:a", "copy") if codec == "aac" else ("-c:a", "aac", "-b:a", AAC_RATE)


def save_sound(film: Path, out: Path, kind: str) -> None:
    """Write the first sound stream of a film to ``out`` as WAV or M4A."""
    require_ffmpeg()
    encoder = _encoder(kind, _codec_of(film))
    run_ffmpeg(*sound_input(film), "-map", "0:a:0", "-vn", *encoder, out)
