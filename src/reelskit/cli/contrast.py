from __future__ import annotations

import argparse
import math
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from reelskit.cli import checks, console
from reelskit.cli.arguments import Commands
from reelskit.delivery.contrast import Color, Text
from reelskit.delivery.settings import Choice, resolve
from reelskit.film import contrast as film_contrast
from reelskit.film import spec as film
from reelskit.film.providers import require_provider
from reelskit.motion import contrast as motion_contrast
from reelskit.motion import spec as motion
from reelskit.standards import MIN_CONTRAST, MIN_LARGE_CONTRAST

MAX_MESSAGES = 10


def _ratio(contrast: float) -> str:
    """Round down, because WCAG does not let 4.499 pass as 4.5."""
    return f"{math.floor(contrast * 10) / 10:g}:1"


def _hex(color: Color) -> str:
    return "#{:02X}{:02X}{:02X}".format(*color)


def _problem(text: Text) -> str:
    worst = text.worst
    found = f"low contrast at {worst.time:g} s in {text}: {_ratio(worst.contrast)}, it needs {text.needed:g}:1"
    advice = f"Put a {text.tone} {text.plate}"
    if better := text.better_color():
        advice += f" or use the color {better[0]} ({_ratio(better[1])})"
    return f"{found}. {advice}"


def _values(text: Text) -> dict[str, object]:
    worst = text.worst
    better = None if text.passes else text.better_color()
    return {
        "scene": text.scene,
        "text": text.text,
        "at_s": worst.time,
        "contrast": round(worst.contrast, 2),
        "needed": text.needed,
        "passes": text.passes,
        "letters": _hex(worst.letters),
        "background": _hex(worst.background),
        "better_color": better[0] if better else None,
    }


def _row(text: Text) -> list[str]:
    worst = text.worst
    cells = [_ratio(worst.contrast), f"{text.needed:g}:1", f"{worst.time:g} s"]
    return [str(text), *cells, _hex(worst.letters), _hex(worst.background)]


def _film_texts(project: Path, path: Path) -> tuple[list[Text], list[str]]:
    """Measure a text film at the frame rate of its render."""
    settings = resolve(project, Choice(None, "1080p"))
    for problem in settings.footage_warnings:
        console.warning(problem)
    spec = replace(film.load_spec(path), fps=settings.fps)
    checks.require_renderable(spec)
    if spec.composition is not None:
        raise ValueError(
            "the text of a composition cannot be measured, because only HyperFrames knows where it is. "
            f"Look at it with `reels frames {project.as_posix()}`"
        )
    require_provider(spec.provider)
    return film_contrast.measure_texts(spec, Path.cwd())


def _motion_texts(project: Path, path: Path) -> tuple[list[Text], list[str]]:
    spec = motion.load_spec(path)
    checks.require_renderable(spec)
    texts, unseen, unread = motion_contrast.measure_texts(spec, Path.cwd())
    if unread:
        console.warning("text in the iframe or the shadow root of the film page is not measured")
    return texts, unseen


def _report(texts: Sequence[Text], unseen: Sequence[str]) -> int:
    console.provide(texts=[], not_measured=unseen)
    if unseen:
        console.warning(f"not measured, because something covers it or it is too small: {', '.join(unseen)}")
    if not texts:
        console.show("The film has no text that can be measured. Text in a picture or a canvas does not count.")
        return 0
    headers = ("TEXT", "LOWEST", "NEEDS", "AT", "LETTERS", "BACKGROUND")
    console.show(console.table(headers, [_row(text) for text in texts]), texts=[_values(text) for text in texts])
    problems = [_problem(text) for text in texts if not text.passes]
    if len(problems) > MAX_MESSAGES:
        problems[MAX_MESSAGES:] = [f"{len(problems) - MAX_MESSAGES} more texts have too little contrast"]
    summary = f"every text has enough contrast: {MIN_CONTRAST:g}:1, or {MIN_LARGE_CONTRAST:g}:1 for large text"
    return console.report(problems, summary)


@console.progress()
def _contrast(args: argparse.Namespace) -> int:
    path = checks.require_engine_file(args.project_dir)
    measure = _motion_texts if path.name == "motion.json" else _film_texts
    return _report(*measure(args.project_dir, path))


def register(commands: Commands) -> None:
    contrast = commands.add_parser("contrast", help="measure if every text can be read on the picture behind it")
    contrast.add_argument("project_dir", type=Path)
    contrast.set_defaults(handler=_contrast)
