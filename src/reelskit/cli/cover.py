from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path

from reelskit.cli import checks, console, json_data, params, ratio, safe_area
from reelskit.cli.arguments import Commands
from reelskit.delivery import stills
from reelskit.delivery.file_type import refuse_folder
from reelskit.delivery.platform_limits import film_conflicts
from reelskit.delivery.profiles import PLATFORMS, RATIOS, SIZES, Platform, Ratio
from reelskit.delivery.settings import Choice, Settings, read_json, resolve, target_ratio
from reelskit.delivery.timing import frame_at, require_moment
from reelskit.film import spec as film
from reelskit.film.providers import require_provider
from reelskit.film.validation import covered_at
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
    return Choice(fps, args.size, ratio=args.ratio, platform=args.platform)


def _platform_ratio(project: Path, platform: Platform, option: str | None) -> Ratio:
    """Return the shape of ``--ratio``, else the own one of the project when the platform takes it, else its first."""
    own = target_ratio(read_json(project / "data" / "reel.json"), option)
    if option or not platform.ratios or own.name in platform.ratios:
        return own
    return RATIOS[platform.ratios[0]]


def _warn_about_covered(path: Path, second: float, settings: Settings, given: Given) -> None:
    """Name the texts of the cover that the platform covers. The picture is saved anyway, as it may be meant so."""
    platform = settings.platform
    for conflict in film_conflicts(platform, settings.ratio, None):
        console.warning(conflict)
    if path.name == "motion.json":
        safe_area.warn_at(motion.load_spec(path, settings.ratio, given), platform, second)
        return
    spec = film.load_spec(path, settings.ratio, given, platform=platform)
    if spec.composition is not None:
        print(f"Note: the text of the film page is not checked, look at the cover for {platform.name} yourself.")
        return
    for problem in covered_at(spec, Path.cwd(), platform, second):
        console.warning(f"film.json: {problem}")


def _cover(args: argparse.Namespace) -> int:
    project: Path = args.project_dir
    path = checks.require_engine_file(project)
    if args.platform:
        args.ratio = _platform_ratio(project, PLATFORMS[args.platform], args.ratio).name
    base = ratio.named(project, "cover", ratio.chosen(args))
    if args.platform:
        base = f"{base}.{args.platform}"
    name = params.named(base, params.choose(args, path))
    out: Path = args.out or claim_results(project) / f"{name}.png"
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
    if args.platform:
        _warn_about_covered(path, args.at, settings, params.given(args))
    return 0


def register(commands: Commands) -> None:
    cover = commands.add_parser("cover", help="save one sharp frame as a cover image (PNG or JPEG)")
    cover.add_argument("project_dir", type=Path)
    cover.add_argument("--at", type=float, required=True, metavar="SECOND", help="moment of the film")
    cover.add_argument("--out", type=Path, help="PNG or JPEG file (default: out/cover.png)")
    cover.add_argument("--size", choices=tuple(SIZES), help="output size (default: project or recommendation)")
    names = tuple(name for name, platform in PLATFORMS.items() if not platform.covers)
    cover.add_argument(
        "--platform", choices=names, help="take its shape and size, and warn about text that its interface covers"
    )
    ratio.add_option(cover)
    cover.add_argument("--grid", action="store_true", help="also save the part that a 3:4 profile grid shows")
    params.add_options(cover)
    cover.set_defaults(handler=_cover)
