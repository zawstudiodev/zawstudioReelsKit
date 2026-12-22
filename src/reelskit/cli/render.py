from __future__ import annotations

import argparse
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.delivery.profiles import QUALITIES, SIZES, Platform
from reelskit.delivery.settings import Choice, Settings, engine_file, read_json, resolve
from reelskit.film import spec as film
from reelskit.film.providers import get_provider
from reelskit.film.validation import validate_film
from reelskit.integrations.events import Event, EventLog
from reelskit.motion import render as motion_render
from reelskit.motion import spec as motion
from reelskit.project import workspace
from reelskit.sound.loudness import measure_integrated_lufs, within_target
from reelskit.standards import FRAME_RATES, TARGET_LUFS

REVIEW_FRAMES = 24


def _report_loudness(file: Path, target: float) -> int:
    measured = measure_integrated_lufs(file)
    ok = within_target(measured, target)
    print(console.status(ok, f"loudness {measured:.1f} LUFS (target {target:g})"))
    return 0 if ok else 1


def _report_file_size(file: Path, platform: Platform) -> int:
    megabytes = file.stat().st_size / 1e6
    ok = platform.max_megabytes is None or megabytes <= platform.max_megabytes
    limit = "no stated limit" if platform.max_megabytes is None else f"limit {platform.max_megabytes} MB"
    print(console.status(ok, f"file size {megabytes:.1f} MB ({platform.name}: {limit})"))
    return 0 if ok else 1


def _logged(project: str, provider: str, settings: Settings, job: Callable[[], Path]) -> Path:
    details: dict[str, str | int | float | bool] = {
        "provider": provider,
        "fps": settings.fps,
        "size": settings.size.name,
        "quality": settings.quality.name,
    }
    log = EventLog(Path.cwd() / workspace.EVENTS)
    log.append(Event("render_started", project, details))
    result = job()
    log.append(Event("render_finished", project, details))
    console.success(f"rendered: {result}")
    return result


def _render_motion(args: argparse.Namespace, path: Path, out: Path, settings: Settings) -> float | None:
    root = Path.cwd()
    spec = replace(motion.load_spec(path), fps=settings.fps)
    if args.fps or args.quality or "samples" not in read_json(path):
        spec = replace(spec, samples=settings.quality.samples(spec.fps, spec.shutter))
    if problems := motion.problems(spec, root):
        raise ValueError("; ".join(problems))
    size, quality, workers = settings.size, settings.quality, args.workers

    def job() -> Path:
        return motion_render.render(spec, root, out, size=size, quality=quality, workers=workers)

    _logged(args.project_dir.name, "motion", settings, job)
    return None if spec.score is None else spec.audio_lufs


def _render_film(args: argparse.Namespace, path: Path, out: Path, settings: Settings) -> float | None:
    root = Path.cwd()
    spec = replace(film.load_spec(path), fps=settings.fps)
    if problems := validate_film(spec, root):
        raise ValueError("; ".join(problems))
    provider = get_provider(args.provider or spec.provider)
    if not provider.available():
        raise RuntimeError(f"provider {provider.name} is not available on this computer")
    size, quality = settings.size, settings.quality
    _logged(args.project_dir.name, provider.name, settings, lambda: provider.render(spec, root, out, size, quality))
    return spec.audio_lufs


def _render(args: argparse.Namespace) -> int:
    project: Path = args.project_dir
    path = engine_file(project)
    if path is None:
        raise FileNotFoundError(f"no motion.json or film.json in {project / 'data'}")
    settings = resolve(project, Choice(args.fps, args.size, args.quality))
    print(f"Settings: {settings}")
    for conflict in settings.platform.conflicts(settings.size):
        print(f"Note: {conflict}.")
    out = args.out or project / "out" / f"{project.name}.mp4"
    engine = _render_motion if path.name == "motion.json" else _render_film
    loudness = engine(args, path, out, settings)
    code = _report_file_size(out, settings.platform)
    return code if args.skip_loudness or loudness is None else max(code, _report_loudness(out, loudness))


def _frames(args: argparse.Namespace) -> int:
    project: Path = args.project_dir
    spec = motion.load_spec(project / "data" / "motion.json")
    times = args.at or [spec.duration * (index + 0.5) / REVIEW_FRAMES for index in range(REVIEW_FRAMES)]
    out = motion_render.contact_sheet(spec, Path.cwd(), times, args.out or project / "out" / "frames.png")
    console.success(f"saved a sheet of {len(times)} frames: {out}")
    return 0


def _loudness(args: argparse.Namespace) -> int:
    return _report_loudness(args.file, args.target)


def register(commands: Commands) -> None:
    render = commands.add_parser("render", help="render data/motion.json or data/film.json to MP4")
    render.add_argument("project_dir", type=Path)
    render.add_argument("--provider", help="engine for film.json (default: the one set in the file)")
    render.add_argument("--out", type=Path, help="output MP4 file")
    render.add_argument("--skip-loudness", action="store_true", help="do not measure loudness after the render")
    render.add_argument("--fps", type=int, choices=FRAME_RATES, help="frame rate (default: project or recommendation)")
    render.add_argument("--size", choices=tuple(SIZES), help="output size (default: project or recommendation)")
    render.add_argument("--quality", choices=tuple(QUALITIES), help="encoder effort and motion blur density")
    render.add_argument("--workers", type=int, default=6, help="browsers used for motion.json (default: 6)")
    render.set_defaults(handler=_render)

    frames = commands.add_parser("frames", help="save a review sheet with frames of a motion.json film")
    frames.add_argument("project_dir", type=Path)
    frames.add_argument("--at", type=float, nargs="+", metavar="SECOND", help="exact moments of the film")
    frames.add_argument("--out", type=Path, help="PNG file (default: out/frames.png)")
    frames.set_defaults(handler=_frames)

    loudness = commands.add_parser("loudness", help="measure the loudness of a finished file (needs ffmpeg)")
    loudness.add_argument("file", type=Path)
    loudness.add_argument("--target", type=float, default=TARGET_LUFS)
    loudness.set_defaults(handler=_loudness)
