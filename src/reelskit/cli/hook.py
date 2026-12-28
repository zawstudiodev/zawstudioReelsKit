from __future__ import annotations

import argparse
from dataclasses import asdict
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.cli.checks import find_film, require_engine_file, require_renderable
from reelskit.delivery import hook
from reelskit.film import spec as film
from reelskit.motion import spec as motion
from reelskit.project import captions, hook_texts
from reelskit.project.results import claim_results
from reelskit.standards import HOOK_S, HOOK_START_S, LAYOUT_SIZE, MIN_VIEW_TEXT_SIZE

STRIP = "hook.png"


def _texts(project: Path) -> tuple[hook_texts.Texts, tuple[int, int]]:
    """Return when the first text comes and how small the texts of the start are."""
    path = require_engine_file(project)
    if path.name == "motion.json":
        spec = motion.load_spec(path)
        require_renderable(spec)
        return hook_texts.from_page(spec, Path.cwd()), (spec.width, spec.height)
    planned = film.load_spec(path)
    found = captions.load(Path(planned.captions.file)) if planned.captions else []
    items = list(map(captions.unmarked, found))
    return hook_texts.from_film(planned, items), planned.size


def _picture_lines(start: hook.Start) -> None:
    times = ", ".join(f"{second:g}" for second in start.changes)
    console.show(
        f"Picture changes in the first {HOOK_S:g} s: {len(start.changes)}" + (f", at {times} s" if times else "")
    )
    console.show(f"The picture moves in {start.moving_share:.0%} of the first {HOOK_S:g} s")


def _sound_line(start: hook.Start) -> None:
    if not start.has_sound:
        console.warning("hook: the film has no sound, the start has only the picture to hold a viewer")
    elif start.first_sound_s is None:
        console.warning(f"hook: no sound in the first {HOOK_S:g} s, start the music, voice or an effect earlier")
    elif start.first_sound_s >= HOOK_START_S:
        console.warning(f"hook: the first sound comes at {start.first_sound_s:g} s, move it into the first second")
    else:
        console.show(f"First sound at {start.first_sound_s:g} s")


def _text_lines(texts: hook_texts.Texts, frame: tuple[int, int]) -> None:
    if texts.unread:
        console.show("Text in a canvas, an iframe or a picture is not measured, look at it in the strip")
    if texts.first_s is None:
        console.warning(f"hook: no text was found in the first {HOOK_S:g} s")
        return
    if texts.first_s >= HOOK_START_S:
        console.warning(f"hook: the first text comes at {texts.first_s:g} s, show it in the first second")
    else:
        console.show(f"First text at {texts.first_s:g} s")
    if texts.smallest_px is None:
        return
    smallest = MIN_VIEW_TEXT_SIZE * min(frame) / min(LAYOUT_SIZE)
    if texts.smallest_px < smallest:
        size = f"the smallest text of the start is {texts.smallest_px:.0f} px"
        console.warning(f"hook: {size}, use at least {smallest:.0f} px")
    else:
        console.show(f"Smallest text of the start: {texts.smallest_px:.0f} px")


def _hook(args: argparse.Namespace) -> int:
    project: Path = args.project_dir
    if not project.is_dir():
        raise FileNotFoundError(f"there is no project folder {project}")
    movie = find_film(project)
    results = claim_results(project)
    texts, frame = _texts(project)
    start = hook.measure(movie)
    strip = hook.save_strip(movie, results / STRIP)
    console.provide(hook={**asdict(start), **asdict(texts)}, strip=str(strip))
    if start.flat_start and (texts.first_s is None or texts.first_s >= HOOK_START_S):
        console.warning("hook: the first second is empty, it shows one flat color and no text")
    elif start.still_start:
        console.warning("hook: the picture stands still in the first second, add movement or a cut")
    _text_lines(texts, frame)
    _picture_lines(start)
    _sound_line(start)
    console.show(f"Strip with a picture every 0.25 s, read it left to right and top to bottom: {strip}")
    return 0


def register(commands: Commands) -> None:
    command = commands.add_parser("hook", help="review the first 3 seconds of a rendered film")
    command.add_argument("project_dir", type=Path)
    command.set_defaults(handler=_hook)
