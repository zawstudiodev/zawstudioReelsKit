"""``render --quality auto``: chooses the CRF from short samples of the film before the whole render."""

from __future__ import annotations

import argparse
import time
from collections.abc import Callable
from dataclasses import replace
from functools import cache, partial
from pathlib import Path

from reelskit.cli import console, params
from reelskit.delivery import auto_quality
from reelskit.delivery.settings import Settings
from reelskit.delivery.timing import Span
from reelskit.film import spec as film
from reelskit.film.providers import require_provider
from reelskit.motion import render as motion_render
from reelskit.motion import spec as motion
from reelskit.project.loudness_target import loudness_target, with_target
from reelskit.standards import AUTO_SHUTTER_SAMPLES, XPSNR_TARGET_DB
from reelskit.work_folder import work_folder

AUTO = "auto"


def _sample_renderer(
    args: argparse.Namespace, path: Path, settings: Settings, folder: Path
) -> tuple[float, int, Callable[[Path, Span], object]]:
    """Return the length and frame rate of the film, and a render of one part of it into a file.

    The soundtrack of an animated film is composed once into ``folder`` for all parts.
    """
    root, size, target = Path.cwd(), settings.size, loudness_target(args.project_dir, settings.platform)
    if path.name == "motion.json":
        page = motion.load_spec(path, settings.ratio, params.given(args))
        page = with_target(replace(page, fps=settings.fps, samples=AUTO_SHUTTER_SAMPLES), target)
        draw = partial(motion_render.render, page, root, size=size, quality=auto_quality.SOURCE, workers=1)
        sound = cache(partial(motion_render.prepare_sound, page, root, folder))
        return page.duration, page.fps, lambda out, span: draw(out, span=span, prepared=sound())
    text = film.load_spec(path, settings.ratio, params.given(args), platform=settings.platform)
    text = with_target(replace(text, fps=settings.fps, provider=args.provider or text.provider), target)
    provider = require_provider(text.provider)
    return (
        text.duration_s,
        text.fps,
        lambda out, span: provider.render(text, root, out, size, auto_quality.SOURCE, span, None),
    )


def choose(args: argparse.Namespace, path: Path, settings: Settings) -> tuple[Settings, float]:
    """Return the settings with the chosen CRF, and the seconds that the choice took."""
    if not auto_quality.measurable():
        console.warning("this ffmpeg has no xpsnr filter, so the film is rendered with standard quality")
        return settings, 0.0
    started = time.monotonic()
    with work_folder() as folder:
        duration, fps, render = _sample_renderer(args, path, settings, folder)
        samples = []
        for number, span in enumerate(auto_quality.sample_spans(duration, fps)):
            file = folder / f"sample-{number}.mp4"
            render(file, span)
            samples.append(auto_quality.Sample(file, span.start))
        found = auto_quality.search(samples, fps, settings.size, settings.quality.codec, folder)
    spent = time.monotonic() - started
    console.provide(auto_crf=found.crf, xpsnr_db=round(found.score_db, 1), xpsnr_worst_db=round(found.worst_db, 1))
    console.provide(xpsnr_worst_s=round(found.worst_s, 2))
    measured = (
        f"quality auto: CRF {found.crf}, XPSNR {found.score_db:.1f} dB, "
        f"weakest frame {found.worst_db:.1f} dB at {found.worst_s:.1f} s"
    )
    if found.reached:
        console.success(measured)
    else:
        console.warning(f"{measured}, below the target of {XPSNR_TARGET_DB:g} dB even at the highest quality")
    return replace(settings, quality=replace(settings.quality, name=AUTO, crf=found.crf)), spent


def report_time(spent: float, render_s: float) -> None:
    if spent:
        console.provide(auto_extra_s=round(spent, 1))
        console.show(f"choosing the quality took {spent:.1f} s more, {spent / render_s:.0%} of the render time")
