from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path

from reelskit.cli import checks, console, json_data, params, ratio
from reelskit.cli.arguments import Commands
from reelskit.delivery import cover_suggestions, stills
from reelskit.delivery.file_type import refuse_folder, require_type
from reelskit.delivery.profiles import SIZES
from reelskit.delivery.settings import Choice, Settings, resolve
from reelskit.delivery.timing import frame_at, require_moment
from reelskit.film import spec as film
from reelskit.film.providers import require_provider
from reelskit.motion import render as motion_render
from reelskit.motion import spec as motion
from reelskit.project.params import NOTHING, Given
from reelskit.project.results import claim_results
from reelskit.work_folder import work_folder


def _motion_still(spec: motion.MotionSpec, second: float, picture: Path, settings: Settings) -> None:
    require_moment(second, spec.duration)
    checks.require_renderable(spec)
    motion_render.still(spec, Path.cwd(), second, picture, settings.size)


def _film_still(spec: film.FilmSpec, second: float, picture: Path, settings: Settings) -> None:
    frame = frame_at(second, spec.duration_s, spec.fps)
    checks.require_renderable(spec)
    require_provider(spec.provider).still(spec, Path.cwd(), frame, picture, settings.size)


def draw(path: Path, second: float, picture: Path, settings: Settings, given: Given = NOTHING) -> None:
    """Save one moment of the film as a lossless picture."""
    if path.name == "motion.json":
        _motion_still(motion.load_spec(path, settings.ratio, given), second, picture, settings)
        return
    spec = film.load_spec(path, settings.ratio, given, platform=settings.platform)
    _film_still(replace(spec, fps=settings.fps), second, picture, settings)


def _choice(path: Path, args: argparse.Namespace) -> Choice:
    """A picture of a page needs no frame rate, so an open one must not start the analysis of the footage."""
    fps = motion.load_spec(path).fps if path.name == "motion.json" else None
    return Choice(fps, args.size, ratio=args.ratio)


def _motion_moments(path: Path, args: argparse.Namespace) -> tuple[list[float], list[bytes], str]:
    spec = motion.load_spec(path, ratio.chosen(args), params.given(args))
    checks.require_renderable(spec)
    times = cover_suggestions.candidate_times(spec.duration)
    return times, motion_render.shots(spec, Path.cwd(), times), "mjpeg"


def _film_moments(path: Path, args: argparse.Namespace) -> tuple[list[float], list[bytes], str]:
    """A text film changes only on whole frames, so its moments are frames at the frame rate of the render."""
    settings = resolve(args.project_dir, Choice(None, "1080p", ratio=args.ratio))
    for problem in settings.footage_warnings:
        console.warning(problem)
    loaded = film.load_spec(path, settings.ratio, params.given(args), platform=settings.platform)
    spec = replace(loaded, fps=settings.fps)
    checks.require_renderable(spec)
    seconds = cover_suggestions.candidate_times(spec.duration_s)
    frames = sorted({frame_at(second, spec.duration_s, spec.fps).first for second in seconds})
    with work_folder("reels-cover-") as folder:
        files = require_provider(spec.provider).stills(spec, Path.cwd(), frames, folder)
        pictures = [file.read_bytes() for file in files]
    return [cover_suggestions.time_of_frame(frame, spec.fps) for frame in frames], pictures, "png"


def _suggest(args: argparse.Namespace, path: Path, out: Path) -> int:
    require_type(out, ".png")
    moments = _motion_moments if path.name == "motion.json" else _film_moments
    times, pictures, codec = moments(path, args)
    chosen = cover_suggestions.best(cover_suggestions.measure(pictures, codec))
    found = [times[index] for index in chosen]
    cover_suggestions.save_sheet([pictures[index] for index in chosen], codec, found, out)
    console.provide(times_s=found)
    listed = ", ".join(f"{second:g}" for second in found)
    console.success(f"saved cover suggestions at {listed} s, best first: {out}")
    return 0


def _cover(args: argparse.Namespace) -> int:
    project: Path = args.project_dir
    path = checks.require_engine_file(project)
    if args.suggest and (args.grid or args.size):
        raise ValueError("--suggest saves a sheet of moments, use --grid and --size together with --at")
    kind = "cover_suggestions" if args.suggest else "cover"
    name = params.named(ratio.named(project, kind, ratio.chosen(args)), params.choose(args, path))
    out: Path = args.out or claim_results(project) / f"{name}.png"
    if args.suggest:
        return _suggest(args, path, out)
    if args.grid:
        refuse_folder(stills.grid_file(out), stills.FORMATS)
    stills.require_format(out)
    settings = resolve(project, _choice(path, args))
    console.provide(at_s=args.at, settings=json_data.render_settings(settings))
    for problem in settings.footage_warnings:
        console.warning(problem)
    with work_folder("reels-cover-") as folder:
        picture = folder / "cover.png"
        draw(path, args.at, picture, settings, params.given(args))
        console.success(f"saved the cover, {settings.size}: {stills.export(picture, out)}")
        if args.grid:
            grid = stills.export(picture, stills.grid_file(out), grid=True)
            console.success(f"saved the part visible in a 3:4 profile grid: {grid}")
    return 0


def register(commands: Commands) -> None:
    cover = commands.add_parser("cover", help="save one sharp frame as a cover image (PNG or JPEG)")
    cover.add_argument("project_dir", type=Path)
    moment = cover.add_mutually_exclusive_group(required=True)
    moment.add_argument("--at", type=float, metavar="SECOND", help="moment of the film")
    moment.add_argument("--suggest", action="store_true", help="save a sheet of sharp, bright moments with their times")
    cover.add_argument("--out", type=Path, help="PNG or JPEG file (default: out/cover.png), PNG with --suggest")
    cover.add_argument("--size", choices=tuple(SIZES), help="output size (default: project or recommendation)")
    ratio.add_option(cover)
    cover.add_argument("--grid", action="store_true", help="also save the part that a 3:4 profile grid shows")
    params.add_options(cover)
    cover.set_defaults(handler=_cover)
