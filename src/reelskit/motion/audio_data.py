"""Measures the sound of a film once, frame by frame, so that the page can move with it.

Every value is from 0 to 1. The same sound gives the same values, so two renders draw the same pictures.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

from reelskit.delivery.video_input import sound_input

if TYPE_CHECKING:
    import numpy as np
    from numpy.typing import NDArray

FILE_NAME = "audio-data.json"
RATE = 22050
WINDOW = 2048
BANDS_HZ = {"bass": (20, 250), "mid": (250, 4000), "high": (4000, RATE // 2)}
RELEASE_S = 0.15
FLOOR_SHARE = 0.05
HIT_RISE = 0.2
HIT_GAP_S = 0.12


def _decode(file: Path, duration: float) -> NDArray[np.float32]:
    import numpy as np

    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg was not found in PATH. Install it and try again.")
    command = ["ffmpeg", "-v", "error", *sound_input(file), "-vn", "-ac", "1", "-ar", str(RATE)]
    result = subprocess.run([*command, "-t", f"{duration:.6f}", "-f", "f32le", "-"], capture_output=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {result.stderr.decode('utf-8', 'replace').strip()[-600:]}")
    return np.frombuffer(result.stdout, dtype=np.float32)


def _smoothed(values: NDArray[np.float64], fps: int) -> NDArray[np.float64]:
    """Rise at once and fall slowly, so small elements do not shake."""
    import numpy as np

    kept = float(np.exp(-1 / (fps * RELEASE_S)))
    found = np.copy(values)
    for i in range(1, len(found)):
        found[i] = max(found[i], found[i - 1] * kept)
    return found


def measure(samples: NDArray[np.float32], fps: int, frames: int) -> dict[str, object]:
    """Return the level, three ranges and the hits of mono sound at 22050 Hz, one value for each frame."""
    import numpy as np

    padded = np.zeros(int(frames * RATE / fps) + WINDOW, dtype=np.float64)
    used = min(len(samples), len(padded) - WINDOW // 2)
    padded[WINDOW // 2 : WINDOW // 2 + used] = samples[:used]
    starts = [round(i * RATE / fps) for i in range(frames)]
    blocks = np.stack([padded[start : start + WINDOW] for start in starts]) * np.hanning(WINDOW)
    power = np.abs(np.fft.rfft(blocks, axis=1)) ** 2
    hertz = np.fft.rfftfreq(WINDOW, 1 / RATE)
    raw = {"level": np.sqrt(power.sum(axis=1))}
    for name, (low, high) in BANDS_HZ.items():
        raw[name] = np.sqrt(power[:, (hertz >= low) & (hertz < high)].sum(axis=1))
    loudest = float(raw["level"].max())
    found: dict[str, object] = {"fps": fps}
    for name, values in raw.items():
        top = max(float(values.max()), loudest * FLOOR_SHARE)
        share = values / top if top > 1e-3 else np.zeros_like(values)
        found[name] = [round(float(value), 3) for value in _smoothed(share, fps)]
    level = raw["level"] / loudest if loudest > 1e-3 else np.zeros(frames)
    rise = np.diff(level, prepend=0.0)
    hits = np.zeros(frames)
    last = -frames
    for i in range(frames):
        if rise[i] >= HIT_RISE and i - last > HIT_GAP_S * fps:
            hits[i], last = 1.0, i
    found["hit"] = [round(float(value), 3) for value in _smoothed(hits, fps)]
    return found


def measure_file(file: Path, fps: int, duration: float) -> dict[str, object]:
    return measure(_decode(file, duration), fps, round(duration * fps))


def save(data: dict[str, object], folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / FILE_NAME
    target.write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8")
    return target
