"""Change the speed of a clip, also along a ramp, and say when slow motion needs more pictures than the clip has.

Every picture of the file is taken at an even rate. Each frame of the film shows a real one where there are enough of
them, and ffmpeg invents pictures only for a slower part.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise
from pathlib import Path
from typing import Any

from reelskit.delivery.frame_rate import picture_rate
from reelskit.film.clip_chain import Filters
from reelskit.standards import SPEED_SOUND_FADE_S

EARLY_FRAMES = 0.1
ENOUGH = 0.99
NEIGHBORS = 3
MAX_TEMPO = 2
HALF_TEMPO_EARLY_S = 0.02
_FORM = "speed must be a number above 0 or points of [second, speed], for example [[0, 1], [1.2, 4]]"
_ORDER = "the seconds of the speed points must be 0 or more and grow from point to point"


@dataclass(frozen=True, slots=True)
class Stretch:
    """Part of a clip whose speed is even, or changes by ``growth`` in every second of the film.

    It begins at the second ``film`` of the clip in the film and at the second ``video`` of the used part of the file.
    """

    film: float
    video: float
    speed: float
    growth: float = 0.0

    def position(self, second: float) -> float:
        passed = second - self.film
        return self.video + passed * (self.speed + self.growth * passed / 2)

    def moment(self, position: float) -> float:
        way = position - self.video
        reached = math.sqrt(self.speed**2 + 2 * self.growth * way) if self.growth else self.speed
        return self.film + 2 * way / (self.speed + reached)

    def expression(self) -> str:
        """Return ``moment`` for ffmpeg. The reached speed becomes its variable 0, and the result its variable 1."""
        way = f"(T-{self.video:.9f})"
        reached = f"st(0,sqrt({self.speed**2:.9f}+{2 * self.growth:.9f}*{way}))"
        return f"{reached};st(1,{self.film:.9f}+2*{way}/({self.speed:.9f}+ld(0)))"


@dataclass(frozen=True, slots=True)
class Ramp:
    """Speed of a clip over the time of the film. Between two points it changes evenly, so the picture never jumps."""

    stretches: tuple[Stretch, ...]

    @classmethod
    def through(cls, points: Sequence[tuple[float, float]]) -> Ramp:
        """Before the first point and after the last one the speed stays the same."""
        stretches = [Stretch(0, 0, points[0][1])]
        steps = [(at, speed, (after - speed) / (end - at)) for (at, speed), (end, after) in pairwise(points)]
        for at, speed, growth in [*steps, (*points[-1], 0.0)]:
            before = stretches[-1]
            if at == before.film:
                stretches.pop()
            elif growth == before.growth == 0:
                continue
            stretches.append(Stretch(at, before.position(at), speed, growth))
        return cls(tuple(stretches))

    @property
    def is_normal(self) -> bool:
        return self.stretches == (Stretch(0, 0, 1),)

    def position(self, second: float) -> float:
        """Return the second of the used part of the file that the film shows at a second of the clip."""
        return [part for part in self.stretches if part.film <= second][-1].position(second)

    def moment(self, position: float) -> float:
        """Return the second of the clip at which the film shows a second of the used part of the file."""
        if position < 0:
            return position / self.stretches[0].speed
        return [part for part in self.stretches if part.video <= position][-1].moment(position)

    def expression(self) -> str:
        """Return ``moment`` for ffmpeg, in a row and not nested, because it limits the depth of an expression."""
        first, *others = self.stretches
        return ";".join([first.expression(), *(f"if(gte(T,{o.video:.9f}),{o.expression()})" for o in others)])

    def lowest(self, length: float = math.inf) -> float:
        """Return the lowest speed in the first seconds of the clip."""
        shown = [part for part in self.stretches if part.film < length] or self.stretches[:1]
        last = shown[-1]
        end = last.speed + last.growth * (length - last.film) if last.growth else last.speed
        return min(end, *(part.speed for part in shown))

    def even_parts(self, length: float) -> list[tuple[float, float, float]]:
        """Return the start, the end and the speed of each part that keeps its speed."""
        ends = [*(part.film for part in self.stretches[1:]), math.inf]
        parts = zip(self.stretches, ends, strict=True)
        return [
            (part.film, min(end, length), part.speed) for part, end in parts if not part.growth and part.film < length
        ]


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _point(value: Any) -> tuple[float, float]:
    if isinstance(value, (list, tuple)) and len(value) == 2 and all(map(_is_number, value)) and value[1] > 0:
        return float(value[0]), float(value[1])
    raise ValueError(_FORM)


def read_ramp(value: object) -> Ramp:
    """Read the speed of a clip: one number, or points with a second of the clip and the speed at it."""
    points = [_point(point) for point in value] if isinstance(value, (list, tuple)) else [_point((0, value))]
    if not points:
        raise ValueError(_FORM)
    if points[0][0] < 0 or any(after <= before for (before, _), (after, _) in pairwise(points)):
        raise ValueError(_ORDER)
    return Ramp.through(points)


@dataclass(frozen=True, slots=True)
class Pace:
    """A clip with its own speed in a film. ``rate`` is the number of pictures in one second of the file.

    ``length`` is how many seconds of the film it fills.
    """

    ramp: Ramp
    rate: Fraction
    fps: int
    length: float = math.inf

    @property
    def lacks_pictures(self) -> bool:
        lowest = self.ramp.lowest(self.length)
        return lowest < 1 and lowest * self.rate < ENOUGH * self.fps

    def shortage(self) -> str:
        """Say how slow the clip can be without invented pictures."""
        lowest = self.ramp.lowest(self.length)
        real = min(1, math.ceil(100 * self.fps / self.rate - 0.1) / 100)
        needed = f"speed {lowest:.3g} needs {self.fps / lowest:.4g} pictures per second"
        given = f"but the clip has {float(self.rate):.4g}"
        invented = "ffmpeg invents the missing ones, so look at the clip in the film"
        return f"{needed}, {given}. {invented}. The lowest speed without invented pictures is {real:.2g}"

    def first_picture(self, frame: int) -> int:
        """Return the picture of the file from which on a frame of the film can be made."""
        return max(0, int(self.ramp.position(frame / self.fps) * self.rate) - NEIGHBORS)

    def pictures(self, frames: int) -> int:
        """Return how many pictures of the file the first frames of the film need."""
        return math.ceil(self.ramp.position(frames / self.fps) * self.rate) + NEIGHBORS

    def picked(self, first: int) -> list[str]:
        """Show a real picture in each frame of the film from the first one on."""
        start = first * 1_000_000 // self.fps / 1_000_000
        moment = f"{self.ramp.expression()};ld(1)-{EARLY_FRAMES / self.fps:.9f}"
        return ["settb=AVTB", f"setpts='({moment})/TB'", f"fps={self.fps}:round=up:start_time={start:.6f}"]

    def invented(self, scale: str, first: int) -> list[str]:
        """Give every picture its moment in the film and fill the gaps.

        Where there are enough pictures, one of them moves exactly to each frame, and ffmpeg takes it as it is. The
        pictures get their final size first, because ffmpeg needs seconds to invent one of 4K.
        """
        enough = float(ENOUGH * self.fps / self.rate)
        exact = f"if(gte(ld(0),{enough:.9f}),floor(ld(1)*{self.fps}+{EARLY_FRAMES})/{self.fps},ld(1))"
        return [
            scale,
            f"tpad=stop={NEIGHBORS}:stop_mode=clone",
            f"settb=1/{1000 * self.fps}",
            f"setpts='({self.ramp.expression()};{exact})/TB'",
            "select='isnan(prev_selected_pts)+gt(pts,prev_selected_pts)'",
            f"minterpolate=fps={self.fps}",
            f"trim=start_pts={first}",
        ]


def read_pace(ramp: Ramp, file: Path, fps: int, length: float = math.inf) -> Pace | None:
    """Return the pace of a clip, or None when it plays at its normal speed."""
    return None if ramp.is_normal else Pace(ramp, picture_rate(file), fps, length)


def speed_steps(
    pace: Pace | None, pictures: Filters, scale: str, first: int = 0, *, is_stabilized: bool
) -> tuple[Filters, Filters]:
    """Return the steps ``frame_rate`` and ``speed`` of a clip from one frame of the film on.

    ``pictures`` takes every picture of the file. Where no other step needs them all, the choice comes at once, so the
    colors of a fast clip are not converted for pictures that nobody sees.
    """
    if pace is None:
        return pictures, ()
    if pace.lacks_pictures:
        return pictures, pace.invented(scale, first)
    if is_stabilized:
        return pictures, pace.picked(first)
    return [*pictures, *pace.picked(first)], ()


def _tempo(speed: float, sample_rate: int) -> list[str]:
    """Change the speed of the sound and keep its pitch. One filter does it well only from half to double speed.

    ``atempo`` repeats short pieces of a slow sound, each a moment before its place, and the delay takes this back.
    """
    count = math.ceil(abs(math.log(speed, MAX_TEMPO)))
    steps = [f"atempo={speed ** (1 / count):.9f}"] * count if count else []
    early = round(HALF_TEMPO_EARLY_S * (1 / speed - 1) * sample_rate)
    return [*steps, f"adelay={early}S:all=1"] if early > 0 else steps


def sound_graph(ramp: Ramp, length: float, sample_rate: int) -> str:
    """Return the filters that play the parts of a sound with one speed, each at its place in the film.

    The sound is off while the speed changes.
    """
    parts = ramp.even_parts(length)
    labels = "".join(f"[part{index}]" for index, _ in enumerate(parts))
    graph = [f"asplit={len(parts)}{labels}"]
    for index, (start, end, speed) in enumerate(parts):
        fade = min(SPEED_SOUND_FADE_S, (end - start) / 2)
        steps = [f"atrim={ramp.position(start):.6f}:{ramp.position(end):.6f}", "asetpts=PTS-STARTPTS"]
        steps += _tempo(speed, sample_rate)
        if start:
            steps.append(f"afade=t=in:d={fade:g}")
        if end < length:
            steps.append(f"afade=t=out:st={end - start - fade:.6f}:d={fade:g}")
        steps += [f"atrim=end={end - start:.6f}", f"adelay={round(start * sample_rate)}S:all=1"]
        graph.append(f"[part{index}]{','.join(steps)}[even{index}]")
    ends = "".join(f"[even{index}]" for index, _ in enumerate(parts))
    return ";".join([*graph, f"{ends}amix=inputs={len(parts)}:normalize=0"])
