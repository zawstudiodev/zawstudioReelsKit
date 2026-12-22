from __future__ import annotations

import json
from dataclasses import dataclass, fields
from pathlib import Path

from reelskit.standards import FRAME_RATES, LAYOUT_SIZE, TARGET_LUFS


@dataclass(frozen=True, slots=True)
class MotionSpec:
    """Settings of an HTML film.

    ``width`` and ``height`` are the layout of the page, not the output size. ``shutter`` is the exposed fraction of
    each frame.
    """

    page: str
    duration: float
    score: str | None = None
    width: int = LAYOUT_SIZE[0]
    height: int = LAYOUT_SIZE[1]
    fps: int = 30
    samples: int = 16
    shutter: float = 0.5
    audio_lufs: float = TARGET_LUFS

    @property
    def frames(self) -> int:
        return round(self.duration * self.fps)

    def sample_times(self, frame: int) -> list[float]:
        """Moments inside the open shutter that are averaged into one motion-blurred frame."""
        return [(frame + index / self.samples * self.shutter) / self.fps for index in range(self.samples)]


def load_spec(path: Path) -> MotionSpec:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if unknown := set(raw) - {field.name for field in fields(MotionSpec)}:
        raise ValueError(f"unknown fields in {path.name}: {', '.join(sorted(unknown))}")
    if missing := {"page", "duration"} - set(raw):
        raise ValueError(f"missing fields in {path.name}: {', '.join(sorted(missing))}")
    spec = MotionSpec(**raw)
    if spec.duration <= 0 or spec.fps <= 0 or spec.samples < 1 or not 0 <= spec.shutter <= 1:
        raise ValueError(f"invalid duration, fps, samples or shutter in {path.name}")
    return spec


def problems(spec: MotionSpec, root: Path) -> list[str]:
    found: list[str] = []
    if (spec.width, spec.height) != LAYOUT_SIZE:
        found.append("motion.json: width and height must be 1080 x 1920, choose the output with --size")
    if spec.fps not in FRAME_RATES:
        found.append(f"motion.json: fps must be one of: {', '.join(map(str, FRAME_RATES))}")
    for source in (spec.page, spec.score):
        if source is not None and not (root / source).is_file():
            found.append(f"motion.json: missing file {source}")
    return found
