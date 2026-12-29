"""``reels render --part`` and ``reels join``: one film drawn by several computers."""

from __future__ import annotations

import argparse
from pathlib import Path

from reelskit import __version__
from reelskit.cli import checks, console, params, render
from reelskit.cli.arguments import Commands
from reelskit.defaults import choose
from reelskit.delivery.output import replacing
from reelskit.delivery.settings import Choice, Settings, resolve
from reelskit.delivery.timing import Span
from reelskit.film.soundtrack import has_sound
from reelskit.motion import render as motion_render
from reelskit.motion import render_cache, split
from reelskit.motion import spec as motion
from reelskit.project import workspace
from reelskit.project.loudness_target import loudness_target, with_target
from reelskit.project.results import claim_results, project_name


def _load(args: argparse.Namespace, path: Path, settings: Settings) -> motion.MotionSpec:
    spec = render.load_motion(args, path, settings, params.given(args))
    checks.require_renderable(spec)
    return with_target(spec, loudness_target(args.project_dir, settings.platform))


def _settings(args: argparse.Namespace) -> Settings:
    return resolve(args.project_dir, Choice(args.fps, args.size, args.quality, args.ratio, args.platform, args.codec))


def _require_motion(project: Path) -> Path:
    path = checks.require_engine_file(project)
    if path.name != "motion.json":
        raise ValueError("a film can be split only when it is made with motion.json")
    return path


@console.progress()
def render_part(args: argparse.Namespace) -> int:
    """Draw one part and save it with its description. Nothing is sent anywhere."""
    refused = {"--from": args.start, "--to": args.end, "--max-size": args.max_size, "--quality auto": None}
    refused |= {"--transparent": args.transparent or None, "--stems": args.stems or None, "--keep": args.keep}
    refused["--quality auto"] = True if args.quality == "auto" else None
    if used := [option for option, value in refused.items() if value is not None]:
        raise ValueError(f"--part does not work with {', '.join(used)}")
    part, parts = split.parse_part(args.part)
    path = _require_motion(args.project_dir)
    params.choose(args, path)
    settings = _settings(args)
    spec, root = _load(args, path, settings), Path.cwd()
    frames = split.part_frames(spec.frames, part, parts)
    folder: Path = args.out or claim_results(args.project_dir) / "parts"
    folder.mkdir(parents=True, exist_ok=True)
    state = render_cache.project_state(spec, root)
    cache = None if args.no_cache else render_cache.open_cache(spec, root, args.cache_limit)
    span = Span(frames.start, frames.stop, spec.fps)
    target = folder / f"{split.stem(part, parts)}.mp4"
    workers = args.workers or choose("workers").value
    with replacing(target) as drawn:
        motion_render.render_segments(spec, root, span, drawn, settings.size, workers, cache)
        if render_cache.project_state(spec, root) != state:
            raise ValueError("the project changed while the part was drawn, render the part again")
    description = split.Description(
        project=project_name(args.project_dir),
        part=part,
        parts=parts,
        first_frame=frames.start,
        frames=len(frames),
        total_frames=spec.frames,
        state=state,
        browser=motion_render.browser_version(),
        fps=spec.fps,
        size=settings.size.name,
        quality=settings.quality.name,
        ratio=settings.ratio.name,
        codec=settings.quality.codec,
        file=target.name,
        sha256=split.digest(target),
    )
    saved = split.save(folder, description)
    console.wrote(target)
    console.wrote(saved)
    console.success(f"part {part}/{parts}: {len(frames)} of {spec.frames} frames, made with kit {__version__}")
    return 0


def _default_project(name: str) -> Path:
    if name != Path(name).name or name in ("", ".", ".."):
        raise ValueError("the description names no project folder, use --project")
    return workspace.PROJECTS / name


def _join_args(args: argparse.Namespace, first: split.Description) -> argparse.Namespace:
    """Return the arguments of a render with the settings of the parts."""
    parser = argparse.ArgumentParser()
    render.add_settings(parser)
    filled = parser.parse_args([])
    filled.command, filled.project_dir = "join", args.project or _default_project(first.project)
    filled.fps, filled.size, filled.quality = first.fps, first.size, first.quality
    filled.ratio, filled.codec, filled.platform = first.ratio, first.codec, None
    filled.given, filled.values, filled.params = args.given, args.values, args.params
    filled.out, filled.start, filled.end = args.out, None, None
    filled.skip_picture_check, filled.skip_loudness, filled.transparent = False, False, False
    return filled


@console.progress()
def join(args: argparse.Namespace) -> int:
    """Check the parts against the local project, then add the sound and encode the film."""
    parts = split.collect(args.folder, args.allow_browser_mix)
    first = parts[0]
    filled = _join_args(args, first)
    path = _require_motion(filled.project_dir)
    params.choose(filled, path)
    settings = _settings(filled)
    spec, root = _load(filled, path, settings), Path.cwd()
    if render_cache.project_state(spec, root) != first.state or spec.frames != first.total_frames:
        advice = "use the same files, --set values and kit version on every computer"
        raise ValueError(f"the parts come from another project version or other settings than this one: {advice}")
    out: Path = filled.out or claim_results(filled.project_dir) / f"{first.project}.mp4"
    segments = [args.folder / part.file for part in parts]
    motion_render.join_segments(spec, root, segments, out, settings.size, settings.quality)
    render._write_tags(filled, path, out, settings)
    console.wrote(out)
    size_code = render.report_file_size(out, settings.platform)
    target = loudness_target(filled.project_dir, settings.platform)
    measured = target if spec.score is not None or has_sound(out) else None
    return max(size_code, render.check_film(filled, path, out, settings, measured)[0])


def register(commands: Commands) -> None:
    parser = commands.add_parser("join", help="join parts of `reels render --part` into the film and add its sound")
    parser.add_argument("folder", type=Path, help="folder with every part and its description")
    parser.add_argument("--project", type=Path, help="folder of the project (default: work/projects/<name of parts>)")
    parser.add_argument("--out", type=Path, help="output MP4 file")
    parser.add_argument(
        "--allow-browser-mix", action="store_true", help="join parts that different browser versions drew"
    )
    params.add_options(parser)
    parser.set_defaults(handler=join)
