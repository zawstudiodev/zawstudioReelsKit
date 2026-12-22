from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from reelskit.standards import LOUDNESS_TOLERANCE_LU, TARGET_LUFS

_LOUDNORM_JSON = re.compile(r"\{[^{}]*\"input_i\"[^{}]*\}")


def parse_loudnorm_output(output: str) -> float:
    """Extract integrated loudness from the JSON printed by the loudnorm filter."""
    blocks = _LOUDNORM_JSON.findall(output)
    if not blocks:
        raise ValueError("ffmpeg printed no loudnorm result")
    return float(json.loads(blocks[-1])["input_i"])


def measure_integrated_lufs(path: Path) -> float:
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg was not found in PATH. Install it and try again.")
    analysis = f"loudnorm=I={TARGET_LUFS:g}:TP=-1.5:LRA=11:print_format=json"
    command = ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", analysis, "-f", "null", "-"]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {result.stderr[-400:]}")
    return parse_loudnorm_output(result.stderr)


def within_target(lufs: float, target: float = TARGET_LUFS, tolerance: float = LOUDNESS_TOLERANCE_LU) -> bool:
    return abs(lufs - target) <= tolerance
