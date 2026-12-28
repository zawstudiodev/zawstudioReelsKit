"""``reels render --transparent``: the animated film without a background, to lay over another video."""

from __future__ import annotations

import argparse
from functools import partial
from pathlib import Path

from reelskit.cli import animations, auto_quality, console
from reelskit.motion import backdrop
from reelskit.motion import render as motion_render
from reelskit.motion.spec import MotionSpec

FORMATS = (".mov", ".webm", "")


def refuse(args: argparse.Namespace, path: Path) -> None:
    """Refuse films and options that a transparent render cannot serve."""
    if path.name != "motion.json":
        raise ValueError("--transparent works only with motion.json, a film.json always has a background")
    given = {
        "--stems": args.stems,
        "--max-size": args.max_size is not None,
        "--keep": args.keep,
        "--codec": args.codec is not None,
        "--quality auto": args.quality == auto_quality.AUTO,
    }
    if unused := [name for name, value in given.items() if value]:
        raise ValueError(f"{', '.join(unused)}: not used with --transparent")


def output(out: Path) -> Path:
    """Check the name of the output. Without a suffix it is a folder for a PNG sequence."""
    if out.suffix.lower() not in FORMATS:
        raise ValueError(f"--transparent writes .mov, .webm or a folder of PNG files, not {out.suffix}")
    if not out.suffix and out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError(f"--transparent needs a new or empty folder for PNG files, {out.name} is not empty")
    return out


def require_clear_page(spec: MotionSpec, root: Path) -> None:
    found = motion_render.survey(spec, root, partial(backdrop.solid_background, spec=spec))
    if found:
        element, second = found
        raise ValueError(
            f"the page sets a solid background on {element} at {second:.2f} s, so nothing behind the film could be "
            "seen. Remove the background of that element, then render with --transparent again"
        )


def render(args: argparse.Namespace, spec: MotionSpec, out: Path, job: partial[Path]) -> Path:
    """Draw the film with ``job``, which is the render of the engine with the settings of the project."""
    require_clear_page(spec, Path.cwd())
    result = job(on_animations=animations.report)
    what = "a folder of PNG files without sound" if not out.suffix else f"a {out.suffix[1:]} file"
    console.success(f"transparent film saved as {what}, with straight (not premultiplied) alpha")
    return result
