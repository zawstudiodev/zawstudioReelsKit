"""``reels bench``: one built-in film drawn with several numbers of browsers and qualities."""

from __future__ import annotations

import contextlib
import json
import os
import platform
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from reelskit import __version__, process_memory
from reelskit.delivery.profiles import QUALITIES, SIZES
from reelskit.motion import render
from reelskit.motion.spec import MotionSpec
from reelskit.work_folder import work_folder

FRAMES = 8 * render.CHUNK_FRAMES
FPS = 30
WORKER_STEPS = (1, 2, 4, 8)
SIZE = SIZES["720p"]
CLOSE_ENOUGH = 0.95
FORMAT = 1

PAGE = """<!doctype html>
<meta charset="utf-8">
<script type="importmap">{ "imports": { "motion": "/@reelskit/motion.js" } }</script>
<style>
body { margin: 0; width: 1080px; height: 1920px; overflow: hidden; background: linear-gradient(#10202c, #39506b) }
.scene { position: absolute; inset: 0 }
h1 { position: absolute; top: 260px; left: 90px; margin: 0; font: 700 130px sans-serif; color: #fff }
.tile { position: absolute; width: 220px; height: 220px; border-radius: 48px; background: #e8683a;
  box-shadow: 0 24px 70px #0009 }
</style>
<main id="stage"></main>
<script type="module">
import { createFilm, el, pose, wobble } from 'motion';
const DURATION = __DURATION__;
const root = el(document.getElementById('stage'), 'section.scene');
el(root, 'h1', 'Render test');
const tiles = Array.from({ length: 12 }, () => el(root, 'div.tile'));
createFilm({ duration: DURATION, ready: document.fonts.ready, scenes: [{ root, from: 0, to: DURATION, update(t) {
  tiles.forEach((tile, i) => pose(tile, {
    x: 90 + (i % 3) * 340 + Math.sin(t * 2 + i) * 120,
    y: 560 + Math.floor(i / 3) * 310 + wobble(t, i) * 90,
    r: t * 90 + i * 30,
  }));
} }] });
</script>
"""


@dataclass(frozen=True, slots=True)
class Result:
    quality: str
    size: str
    workers: int
    seconds: float
    fps: float
    memory_mb: int


def worker_steps(cpus: int) -> list[int]:
    """Return the numbers of browsers to try, the most telling ones first."""
    steps = {step for step in WORKER_STEPS if step <= max(cpus, 1)}
    return sorted(steps, key=lambda step: (4, 8, 2, 1).index(step))


def recommended(results: Sequence[Result]) -> int:
    """Return the fewest workers that are nearly as fast as the fastest.

    The best quality with two or more numbers of workers counts, because one number cannot be compared.
    """
    groups = [[result for result in results if result.quality == quality] for quality in reversed(list(QUALITIES))]
    measured = next((group for group in groups if len(group) > 1), None) or next(filter(None, groups), None)
    if measured is None:
        raise ValueError("nothing was measured")
    best = max(result.fps for result in measured)
    return min(result.workers for result in measured if result.fps >= CLOSE_ENOUGH * best)


def expected_seconds(done: Sequence[Result], quality: str, workers: int) -> float:
    """Guess the time of a run from the nearest run of the same quality, on the careful side."""
    same = [result for result in done if result.quality == quality]
    if not same:
        return 0
    near = min(same, key=lambda result: abs(result.workers - workers))
    return near.seconds * max(1, near.workers / workers)


def film(folder: Path, frames: int = FRAMES) -> MotionSpec:
    """Write the built-in film into the folder."""
    duration = frames / FPS
    (folder / "data").mkdir(exist_ok=True)
    (folder / "data" / "motion.json").write_text("{}", encoding="utf-8")
    (folder / "bench.html").write_text(PAGE.replace("__DURATION__", repr(duration)), encoding="utf-8")
    return MotionSpec(page="bench.html", duration=duration, fps=FPS)


@contextlib.contextmanager
def _peak() -> Iterator[list[int]]:
    peak = [process_memory.used_bytes()]
    done = threading.Event()

    def watch() -> None:
        while not done.wait(0.25):
            peak[0] = max(peak[0], process_memory.used_bytes())

    thread = threading.Thread(target=watch, daemon=True)
    thread.start()
    try:
        yield peak
    finally:
        done.set()
        thread.join()


def draw(spec: MotionSpec, root: Path, quality: str, workers: int) -> Result:
    chosen = QUALITIES[quality]
    spec = replace(spec, samples=chosen.samples(spec.fps, spec.shutter))
    with _peak() as peak:
        started = time.perf_counter()
        render.render(spec, root, root / "bench.mp4", size=SIZE, quality=chosen, workers=workers)
        seconds = time.perf_counter() - started
    speed = round(spec.frames / seconds, 2)
    return Result(quality, SIZE.name, workers, round(seconds, 2), speed, peak[0] // 1_000_000)


def run(
    qualities: Sequence[str],
    workers: Sequence[int],
    budget: float,
    report: Callable[[Result], None],
    measure: Callable[[MotionSpec, Path, str, int], Result] = draw,
    clock: Callable[[], float] = time.monotonic,
) -> tuple[list[Result], list[tuple[str, int]]]:
    """Measure every pair that fits into the time. Return the results and the pairs left out."""
    results: list[Result] = []
    skipped: list[tuple[str, int]] = []
    started = clock()
    with work_folder() as root:
        spec = film(root)
        for quality in qualities:
            for count in workers:
                if results and clock() - started + expected_seconds(results, quality, count) >= budget:
                    skipped.append((quality, count))
                    continue
                results.append(measure(spec, root, quality, count))
                report(results[-1])
    return results, skipped


def document(results: Sequence[Result]) -> dict[str, Any]:
    return {
        "format": FORMAT,
        "kit": __version__,
        "system": f"{platform.system()} {platform.machine()}",
        "cpus": os.cpu_count() or 1,
        "frames": FRAMES,
        "recommended_workers": recommended(results),
        "results": [asdict(result) for result in results],
    }


def load(path: Path) -> list[Result]:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if data["format"] != FORMAT or data["frames"] != FRAMES:
            raise ValueError("it measured another film")
        return [Result(**result) for result in data["results"]]
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"{path}: not a result of this `reels bench` ({error})") from None


def changes(old: Sequence[Result], new: Sequence[Result]) -> list[tuple[str, int, float, float, float]]:
    """Return quality, workers, old and new frames per second and the difference in percent of the shared pairs."""
    before = {(result.quality, result.workers): result.fps for result in old}
    return [
        (result.quality, result.workers, was, result.fps, (result.fps - was) / was * 100)
        for result in new
        if (was := before.get((result.quality, result.workers)))
    ]
