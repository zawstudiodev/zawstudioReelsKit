"""Progress of a list film: a bar, segments or a counter, worked out from the times of the scenes."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

from reelskit.delivery.profiles import Platform, Ratio
from reelskit.film.effects import is_hex_color
from reelskit.film.scene import Scene
from reelskit.standards import (
    LAYOUT_SIZE,
    MIN_PROGRESS_WIDTH_PX,
    PROGRESS_BAR_PX,
    PROGRESS_GAP_PX,
    PROGRESS_SEGMENT_GAP_PX,
    PROGRESS_TEXT_PX,
    PROGRESS_TRACK_OPACITY,
    SAFE_MARGIN,
)

STYLES = ("bar", "segments", "counter")


@dataclass(frozen=True, slots=True)
class Progress:
    """How much of a list is left. ``skip_first`` and ``skip_last`` leave out the scenes of an intro and an ending."""

    style: str = "bar"
    color: str = "#FFFFFF"
    skip_first: int = 0
    skip_last: int = 0
    y: int | None = None
    width: int | None = None

    def __post_init__(self) -> None:
        if self.style not in STYLES:
            raise ValueError(f"unknown progress style '{self.style}', use one of: {', '.join(STYLES)}")
        if not is_hex_color(self.color):
            raise ValueError(f"invalid progress color: {self.color}")
        if min(self.skip_first, self.skip_last) < 0:
            raise ValueError("skip_first and skip_last cannot be negative")

    @property
    def height(self) -> int:
        return PROGRESS_TEXT_PX if self.style == "counter" else PROGRESS_BAR_PX

    @property
    def headroom(self) -> int:
        """Return how much of the uncovered height a named place of a text leaves to the progress."""
        return self.height + 2 * PROGRESS_GAP_PX

    def steps(self, scenes: Sequence[Scene]) -> list[Scene]:
        """Return the scenes that count, in the order in which they are shown."""
        ordered = sorted(scenes, key=lambda scene: scene.start)
        return ordered[self.skip_first : max(len(ordered) - self.skip_last, 0)]

    def resolved(self, platform: Platform, ratio: Ratio) -> Progress:
        """Fill in the place below the top part that the platform covers, as wide as its sides leave free."""
        zones = platform.zones_for(ratio)
        side = max(zones.left, zones.right, SAFE_MARGIN)
        return replace(
            self,
            y=zones.top + PROGRESS_GAP_PX if self.y is None else self.y,
            width=ratio.width - 2 * side if self.width is None else self.width,
        )

    def size_problems(self, ratio: Ratio) -> list[str]:
        assert self.y is not None and self.width is not None
        problems: list[str] = []
        if not MIN_PROGRESS_WIDTH_PX <= self.width <= ratio.width:
            limits = f"from {MIN_PROGRESS_WIDTH_PX} to {ratio.width} px"
            problems.append(f"progress: width is {self.width}, it must be {limits}")
        if not 0 <= self.y <= ratio.height - self.height:
            problems.append(f"progress: y is {self.y}, it must be from 0 to {ratio.height - self.height} px")
        return problems

    def grown(self, factor: float) -> Progress:
        assert self.y is not None and self.width is not None
        return replace(self, y=round(self.y * factor), width=round(self.width * factor))


def _enabled(first: int, end: int) -> str:
    return f"enable=gte(n\\,{first})*lt(n\\,{end})"


def layers(
    progress: Progress, scenes: Sequence[Scene], size: tuple[int, int], fps: int, duration: float, font: str
) -> tuple[list[str], list[str]]:
    """Return the source chains and the drawing filters of the progress, in the pixels of the output."""
    steps = progress.steps(scenes)
    if not steps:
        return [], []
    assert progress.y is not None and progress.width is not None
    scale = min(size) / min(LAYOUT_SIZE)
    color = "0x" + progress.color[1:]
    times = [step.frames(fps) for step in steps]
    first, last = times[0].start, max(frames.stop for frames in times)
    if progress.style == "counter":
        return [], [
            f"drawtext=fontfile={font}:text={number}/{len(steps)}:expansion=none"
            f":fontsize={round(progress.height * scale)}:fontcolor={color}:x=(w-text_w)/2:y={progress.y}"
            f":shadowx={round(2 * scale)}:shadowy={round(2 * scale)}:shadowcolor=black@0.6"
            f":{_enabled(frames.start, frames.stop)}"
            for number, frames in enumerate(times, 1)
        ]
    height = max(round(progress.height * scale), 2)
    left = (size[0] - progress.width) // 2
    if progress.style == "bar":
        parts = [(left, progress.width, range(first, last))]
    else:
        gap = round(PROGRESS_SEGMENT_GAP_PX * scale)
        each = max((progress.width - gap * (len(steps) - 1)) // len(steps), 1)
        parts = [(left + index * (each + gap), each, frames) for index, frames in enumerate(times)]
    sources: list[str] = []
    drawing: list[str] = []
    for index, (x, width, frames) in enumerate(parts):
        box = f"drawbox=x={x}:y={progress.y}:w={width}:h={height}:t=fill"
        drawing.append(f"{box}:color={color}@{PROGRESS_TRACK_OPACITY:g}:{_enabled(first, last)}")
        if frames.stop < last:
            drawing.append(f"{box}:color={color}:{_enabled(frames.stop, last)}")
        run = max(len(frames) - 1, 1)
        shown = f"{width}*(1-clip((n-{frames.start})/{run}\\,0\\,1))"
        sources.append(
            f"color=c={color}:s={width}x{height}:r={fps}:d={duration:g},format=rgba,"
            f"pad={2 * width}:{height}:0:0:color=black@0,crop={width}:{height}:x={shown}:y=0[step{index}]"
        )
        drawing.append(f"[step{index}]overlay=x={x}:y={progress.y}:format=rgb:{_enabled(frames.start, frames.stop)}")
    return sources, drawing
