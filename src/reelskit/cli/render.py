from __future__ import annotations

import argparse
import contextlib
import json
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict, replace
from functools import partial
from pathlib import Path

from reelskit import plugins, progress
from reelskit.cli import (
    animations,
    auto_quality,
    checks,
    console,
    history,
    interface,
    json_data,
    notify,
    params,
    phone,
    platforms,
    ratio,
    safe_area,
    stems,
    transparent,
    versions,
)
from reelskit.cli.arguments import Commands, interval, positive
from reelskit.cli.loop import check_after_render
from reelskit.cli.loudness import (
    explain_quiet,
    measure_or_explain,
    print_loudness,
    print_report,
    target_of,
    warn_about_peak,
)
from reelskit.defaults import SETTINGS, choose
from reelskit.delivery import cut_freshness, hardware, metadata, size_fit
from reelskit.delivery.encoding import require_encoder, save_8_bit
from reelskit.delivery.file_type import require_type
from reelskit.delivery.interface import INTERFACES
from reelskit.delivery.output import require_unused
from reelskit.delivery.picture_check import FROZEN, Part, unexpected_parts
from reelskit.delivery.platform_limits import codec_conflicts, film_conflicts
from reelskit.delivery.profiles import CODECS, QUALITIES, SIZES, Platform, Quality
from reelskit.delivery.settings import Choice, Settings, read_json, resolve, target_platform
from reelskit.delivery.timing import Span, choose_span, frame_at, frame_name, require_moment, series_frames
from reelskit.film import sheet
from reelskit.film import spec as film
from reelskit.film.clip_voice import loud_clips
from reelskit.film.clips import read_parts, steadied
from reelskit.film.providers import PROVIDERS, require_provider
from reelskit.film.soundtrack import has_sound
from reelskit.film.stabilize import Plan, strength
from reelskit.film.tracks import voice_over_music
from reelskit.integrations import outgoing
from reelskit.integrations.events import Event, EventLog
from reelskit.motion import render as motion_render
from reelskit.motion import render_cache
from reelskit.motion import spec as motion
from reelskit.project import language, workspace
from reelskit.project.config import film_length, length_notes, target_notes
from reelskit.project.loudness_target import after_volume, loudness_target, with_target
from reelskit.project.params import Chosen, Given
from reelskit.project.results import claim_results, project_name, results_place
from reelskit.project.scaffold import path_from_run_folder
from reelskit.shell import open_file
from reelskit.sound import phone as phone_sound
from reelskit.sound.target import LoudnessTarget
from reelskit.standards import FRAME_RATES, MIN_VOICE_OVER_MUSIC_DB, TARGET_LUFS

REVIEW_FRAMES = 24

type SheetDrawer = Callable[..., Path]

FAILURE_REASONS: tuple[tuple[type[BaseException], str], ...] = (
    (KeyboardInterrupt, "stopped by the user"),
    (FileNotFoundError, "missing file"),
    (PermissionError, "no access to a file"),
    (OSError, "file error"),
    (ValueError, "invalid film"),
    (RuntimeError, "engine error"),
)


def _report_loudness(file: Path, target: LoudnessTarget) -> tuple[int, float | None]:
    sound = measure_or_explain(file, target)
    if sound is None:
        return 1, None
    code = print_loudness(sound.integrated, target)
    warn_about_peak(sound, target)
    explain_quiet(sound, target)
    return code, sound.integrated


def report_file_size(file: Path, platform: Platform) -> int:
    megabytes = file.stat().st_size / 1e6
    console.provide(file_size_mb=megabytes, max_file_size_mb=platform.max_megabytes)
    ok = platform.max_megabytes is None or megabytes <= platform.max_megabytes
    limit = "no stated limit" if platform.max_megabytes is None else f"limit {platform.max_megabytes} MB"
    print(console.status(ok, f"file size {megabytes:.1f} MB ({platform.name}: {limit})"))
    return 0 if ok else 1


def _planned_stills(path: Path, settings: Settings, given: Given) -> list[Part]:
    """Return the scenes of ``film.json`` without a clip. Their text stands still by design."""
    if path.name == "motion.json":
        return []
    scenes = film.load_spec(path, settings.ratio, given, platform=settings.platform).scenes
    return [Part(FROZEN, scene.start, scene.end) for scene in scenes if scene.clip is None]


def _warn_about_parts(args: argparse.Namespace, path: Path, out: Path, settings: Settings) -> None:
    """Name black, frozen and silent parts. They never change the exit code, because they can be there on purpose."""
    if args.skip_picture_check:
        return
    try:
        found = unexpected_parts(out, (*settings.allowed_parts, *_planned_stills(path, settings, params.given(args))))
    except (OSError, RuntimeError, ValueError) as error:
        console.warning(f"the film was not checked for black, frozen and silent parts: {error}")
        return
    console.provide(unexpected_parts=found)
    if not found:
        console.success("no unexpected black, frozen or silent parts")
        return
    for part in found:
        console.warning(str(part))
    example = json.dumps({"allowed_parts": [asdict(found[0])]})
    print(f"Note: look at each of these parts in the film. To keep one, allow it in data/reel.json: {example}")


def _failure_reason(error: BaseException) -> str:
    """Name the kind of failure. The message itself can hold file paths, so it never reaches the log."""
    return next((reason for kind, reason in FAILURE_REASONS if isinstance(error, kind)), "unexpected error")


def _logged(
    args: argparse.Namespace, provider: str, settings: Settings, span: Span | None, job: Callable[[], Path]
) -> Path:
    """Run a render and record how it started and ended."""
    project = project_name(args.project_dir)
    details: dict[str, str | int | float | bool] = {
        "folder": path_from_run_folder(args.project_dir),
        "provider": provider,
        "fps": settings.fps,
        "size": settings.size.name,
        "quality": settings.quality.name,
    }
    if ratio.is_other(args.project_dir, settings.ratio):
        details["ratio"] = settings.ratio.name
    if args.chosen.changed:
        details["with_values"] = True
    if getattr(args, "transparent", False):
        details["transparent"] = True
    if span is not None:
        details |= {"preview": True, "from": span.start, "to": span.start + span.duration}
    console.provide(engine=provider, preview=span and {"from_s": details["from"], "to_s": details["to"]})
    log = EventLog(Path.cwd() / workspace.EVENTS)
    log.append(Event("render_started", project, details))
    started = time.monotonic()
    try:
        result = job()
    except BaseException as error:
        details |= {"seconds": round(time.monotonic() - started, 1), "reason": _failure_reason(error)}
        log.append(Event("render_failed", project, details))
        if not isinstance(error, KeyboardInterrupt):
            _send_webhooks(args, "failed", "failed", span, time.monotonic() - started)
        raise
    seconds = time.monotonic() - started
    log.append(Event("render_finished", project, details | {"seconds": round(seconds, 1)}))
    _send_webhooks(args, "finished", "finished", span, seconds)
    console.success(f"rendered: {result}")
    return result


def _send_webhooks(args: argparse.Namespace, event: str, status: str, span: Span | None, seconds: float) -> None:
    """Tell the addresses of ``work/webhooks.json`` about a whole film. A preview tells nobody."""
    if span is None:
        length = film_length(args.project_dir)
        outgoing.send(event, project_name(args.project_dir), status, length, seconds, console.warning)


def _is_preview(args: argparse.Namespace) -> bool:
    return args.start is not None or args.end is not None


def _measures_loudness(args: argparse.Namespace) -> bool:
    return not args.skip_loudness and not _is_preview(args)


def _report_steady(clips: Sequence[tuple[str, Plan]]) -> None:
    """Name the zoom of every stabilized clip, because it takes away the edge of the picture."""
    facts = [{"clip": name, "zoom": round(plan.zoom, 3), "strength": round(plan.used, 2)} for name, plan in clips]
    console.provide(stabilized=facts)
    for name, plan in clips:
        message = f"{name}: stabilized, zoom {plan.zoom:.0%}"
        if plan.used == plan.asked:
            console.success(message)
            continue
        advice = "Look at the clip in the film, a calmer recording gives a steadier picture"
        weaker = f"strength {plan.used:.2f} instead of {plan.asked:.2f}, because more would cut off too much"
        console.warning(f"{message}, {weaker}. {advice}")


def _warn_about_length(project: Path, fps: int, page: float | None = None) -> None:
    for note in length_notes(project, fps, page):
        console.warning(note)


def load_motion(args: argparse.Namespace, path: Path, settings: Settings, given: Given) -> motion.MotionSpec:
    """Load an animated film as it is rendered. Another frame rate or quality also replaces the samples of its file."""
    spec = replace(motion.load_spec(path, settings.ratio, given), fps=settings.fps)
    if args.fps or args.quality or "samples" not in read_json(path):
        return replace(spec, samples=settings.quality.samples(spec.fps, spec.shutter))
    return spec


def _report_reuse(reused: int, total: int) -> None:
    console.provide(reused_parts=reused, parts=total)
    if reused:
        console.success(f"reused {reused} of {total} parts")


def _render_motion(args: argparse.Namespace, path: Path, out: Path, settings: Settings) -> LoudnessTarget | None:
    root = Path.cwd()
    spec = load_motion(args, path, settings, params.given(args))
    checks.require_renderable(spec)
    target = loudness_target(args.project_dir, settings.platform)
    spec = with_target(spec, target)
    span = choose_span(args.start, args.end, spec.duration, spec.fps) if _is_preview(args) else None
    size, quality, workers = settings.size, settings.quality, args.workers or choose("workers").value
    warn = partial(_warn_about_length, args.project_dir, spec.fps)
    inspect = None if span else partial(safe_area.warn, spec, (settings.platform, *settings.others))

    cache = None if args.no_cache else render_cache.open_cache(spec, root, args.cache_limit)
    render = partial(motion_render.render, spec, root, out, size=size, quality=quality, workers=workers, span=span)
    if cache is not None:
        render = partial(render, cache=cache, on_reuse=_report_reuse)

    def job() -> Path:
        with stems.saving(args, out, args.stems_name or _output(args, args.chosen), spec.frames / spec.fps) as on_sound:
            return render(
                on_length=warn,
                on_steady=_report_steady,
                inspect=inspect,
                on_sound=on_sound,
                on_animations=animations.report,
            )

    _logged(args, "motion", settings, span, job)
    return target if _measures_loudness(args) and (spec.score is not None or has_sound(out)) else None


def _settings(args: argparse.Namespace) -> Settings:
    quality = "standard" if args.quality == auto_quality.AUTO else args.quality
    choice = Choice(args.fps, args.size, quality, args.ratio, args.platform, args.codec)
    return resolve(args.project_dir, choice)


def _render_clear(args: argparse.Namespace, path: Path, settings: Settings) -> int:
    """Render the film without a background. Checks of the finished MP4, its tags and its size are not for it."""
    transparent.refuse(args, path)
    spec = load_motion(args, path, settings, params.given(args))
    checks.require_renderable(spec)
    spec = with_target(spec, loudness_target(args.project_dir, settings.platform))
    out = transparent.output(args.out or _output(args, params.choose(args, path)).with_suffix(".mov"))
    span = choose_span(args.start, args.end, spec.duration, spec.fps) if _is_preview(args) else None
    job = partial(
        motion_render.render_clear,
        spec,
        Path.cwd(),
        out,
        size=settings.size,
        workers=args.workers or choose("workers").value,
        span=span,
        on_steady=_report_steady,
    )
    _logged(args, "motion", settings, span, lambda: transparent.render(args, spec, out, job))
    if args.open and out.suffix:
        _open_film(out)
    return 0


def _report_voice(spec: film.FilmSpec, root: Path) -> None:
    """Say how clear the voice is over the music, before the long part of a render."""
    difference = voice_over_music(spec, root)
    console.provide(voice_over_music_db=difference)
    if difference is None:
        return
    decibels = round(difference)
    message = f"voice is {abs(decibels)} dB {'above' if decibels >= 0 else 'below'} the music"
    if decibels >= MIN_VOICE_OVER_MUSIC_DB:
        console.success(message)
    else:
        advice = "lower the volume of music or raise duck_db in film.json"
        console.warning(f"{message}, it needs at least {MIN_VOICE_OVER_MUSIC_DB:g} dB to be clear: {advice}")


def _report_steady_scenes(spec: film.FilmSpec, root: Path) -> None:
    """Measure the shake before the long part of a render, which then takes the result from the cache."""
    if any(scene.clip and strength(scene.clip.stabilize) for scene in spec.scenes):
        parts = steadied(read_parts(spec, root), root, spec.fps)
        _report_steady([(part.clip.file, part.plan) for part in parts if part.plan is not None])


def _warn_about_loud_clips(spec: film.FilmSpec, root: Path) -> None:
    for number, decibels in loud_clips(spec, root).items():
        side = "above" if decibels >= 0 else "below"
        console.warning(
            f"voice is {abs(decibels)} dB {side} the clip in scene {number}, it needs at least "
            f"{MIN_VOICE_OVER_MUSIC_DB:g} dB to be clear: lower the volume of the clip"
        )


def _render_film(args: argparse.Namespace, path: Path, out: Path, settings: Settings) -> LoudnessTarget | None:
    root = Path.cwd()
    spec = film.load_spec(path, settings.ratio, params.given(args), platform=settings.platform)
    spec = replace(spec, fps=settings.fps, provider=args.provider or spec.provider)
    checks.require_renderable(spec)
    target = loudness_target(args.project_dir, settings.platform)
    spec = with_target(spec, target)
    recordings = [root / file for file in spec.recordings]
    require_unused(out, recordings)
    provider = require_provider(spec.provider)
    span = choose_span(args.start, args.end, spec.duration_s, spec.fps) if _is_preview(args) else None
    _warn_about_length(args.project_dir, spec.fps)
    if span is None:
        checks.warn_about_platform(spec, settings.platform)

    if plugin := plugins.current().providers.get(provider.name):
        console.show(f"the plugin {plugin.label} renders this film")

    def job() -> Path:
        _report_voice(spec, root)
        _report_steady_scenes(spec, root)
        _warn_about_loud_clips(spec, root)
        length = round(spec.duration_s * spec.fps) / spec.fps
        if args.stems and spec.mask:
            console.warning("mask.json: the files of --stems are not masked")
        with stems.saving(args, out, args.stems_name or _output(args, args.chosen), length, recordings) as on_sound:
            return provider.render(spec, root, out, settings.size, settings.quality, span, on_sound)

    _logged(args, provider.name, settings, span, job)
    return after_volume(target, spec) if _measures_loudness(args) and has_sound(out) else None


def _output(args: argparse.Namespace, chosen: Chosen) -> Path:
    """Choose the MP4 file. A preview never replaces the full render."""
    project: Path = args.project_dir
    folder = results_place(project) if args.out else claim_results(project)
    name = params.named(ratio.named(project, project_name(project), ratio.chosen(args)), chosen)
    name = ".".join([name, *language.current()])
    full: Path = folder / f"{name}.mp4"
    if not _is_preview(args):
        return args.out or full
    out: Path = args.out or full.with_name(f"{full.stem}.preview.mp4")
    if out.resolve() == full.resolve():
        raise ValueError(f"a preview cannot replace the full render {full}, choose another --out")
    return out


def film_file(args: argparse.Namespace) -> Path:
    """Return the file that the film is made from, and refuse options that have no effect on it."""
    path = checks.require_engine_file(args.project_dir)
    if path.name == "motion.json" and path.with_name("film.json").is_file():
        print(f"Note: {path.parent} has motion.json and film.json, so motion.json is rendered.")
    refuse_options_without_effect(args, path)
    return path


def refuse_options_without_effect(args: argparse.Namespace, path: Path) -> None:
    if path.name == "motion.json" and args.provider is not None:
        raise ValueError(f"--provider works only with film.json, and {path} is rendered by the motion engine")
    if path.name == "film.json" and args.workers is not None:
        raise ValueError(f"--workers works only with motion.json, and {path} is rendered by its film provider")
    if args.stems and _is_preview(args):
        raise ValueError("--stems saves only the whole film, remove --from and --to")


def _fit(args: argparse.Namespace, out: Path, quality: Quality) -> None:
    """Encode the film again when it is larger than ``--max-size``, and say what that costs."""
    progress.start("size limit")
    limit: int = args.max_size
    found = size_fit.fit(out, limit, quality)
    console.provide(max_size_mb=limit / 1e6)
    if not found.video_bps:
        message = f"the film is {size_fit.size_text(found.size)}, under --max-size {size_fit.size_text(limit)}"
        console.success(f"{message}, so it was not encoded again")
        return
    console.success(
        f"fitted into {size_fit.size_text(limit)}: {size_fit.size_text(found.size)}, picture "
        f"{found.video_bps / 1e6:.1f} Mbps, sound {found.sound_bps / 1000:.0f} kbps"
    )
    if note := size_fit.advice(found.film, limit):
        console.warning(note)


def _film_tags(args: argparse.Namespace, path: Path, settings: Settings) -> metadata.Tags:
    chapters: tuple[metadata.Chapter, ...] = ()
    if path.name == "film.json":
        spec = film.load_spec(path, settings.ratio, params.given(args), platform=settings.platform)
        chapters = metadata.chapters_of([(scene.start, scene.name) for scene in spec.scenes], spec.duration_s)
    else:
        page = motion.load_spec(path, settings.ratio, params.given(args))
        chapters = metadata.chapters_of([(chapter.start, chapter.name) for chapter in page.chapters], page.duration)
    return metadata.project_tags(read_json(path.with_name("reel.json")), chapters)


def _write_tags(args: argparse.Namespace, path: Path, out: Path, settings: Settings) -> None:
    """Write the filled fields of ``reel.json`` and the chapters into the film, or take everything out."""
    if args.no_metadata:
        metadata.write(out, None)
        console.success("the film file has no tags and no chapters")
        return
    tags = _film_tags(args, path, settings)
    if not tags:
        return
    metadata.write(out, tags)
    written = [name for name in tags.values if name != "project"] + (["language"] if tags.language else [])
    written += [f"{len(tags.chapters)} chapters"] if tags.chapters else []
    console.success(f"{', '.join(written)} written into the film file")


def _finished(engine: versions.Engine) -> versions.Engine:
    """Add the work on the finished file of a whole film: the size limit and the tags."""

    def render(args: argparse.Namespace, path: Path, out: Path, settings: Settings) -> LoudnessTarget | None:
        target = engine(args, path, out, settings)
        if not _is_preview(args):
            if args.max_size is not None:
                _fit(args, out, settings.quality)
            _write_tags(args, path, out, settings)
        if settings.quality.depth == 10:
            copy = save_8_bit(out, settings.fps, settings.size, settings.quality)
            console.success(f"8-bit H.264 copy saved: {copy}")
        return target

    return render


def _deep_quality(args: argparse.Namespace, path: Path, quality: Quality) -> Quality:
    """Return the quality with 10 bits, which only a text film drawn by ffmpeg can fill."""
    if quality.codec == CODECS[0]:
        raise ValueError("--depth 10 needs --codec hevc or --codec av1")
    if path.name != "film.json" or film.load_spec(path).provider != "ffmpeg":
        raise ValueError("--depth 10 works only for a text film drawn by ffmpeg, a browser captures 8 bits")
    if args.max_size is not None:
        raise ValueError("--max-size encodes in 8 bits, it cannot be used with --depth 10")
    return replace(quality, depth=10)


def make_film(args: argparse.Namespace, path: Path, out: Path, settings: Settings) -> LoudnessTarget | None:
    """Render the film with its engine and return the loudness that it should have, or None when nobody measures it."""
    if args.depth == 10:
        settings = replace(settings, quality=_deep_quality(args, path, settings.quality))
    if settings.quality.codec != CODECS[0]:
        require_encoder(settings.quality.codec)
    quality, note = hardware.choose_encoder(args.encoder, settings.quality, _is_preview(args))
    if note:
        console.warning(note)
    if quality.encoder:
        console.provide(encoder=quality.encoder)
        if args.encoder != "auto":
            console.success(f"encoding with {quality.encoder} of the graphics card")
        settings = replace(settings, quality=quality)
    engine: versions.Engine = _render_motion if path.name == "motion.json" else _render_film
    return versions.run_engine(_finished(engine), project_name(args.project_dir), args, path, out, settings)


def _show_fit(path: Path) -> None:
    with contextlib.suppress(ImportError, OSError, RuntimeError, ValueError):
        spec = film.load_spec(path)
        if any(audio.fit for audio in spec.sounds.values()):
            from reelskit.cli import fit

            fit.show(spec, Path.cwd())


def check_film(
    args: argparse.Namespace, path: Path, film: Path, settings: Settings, target: LoudnessTarget | None
) -> tuple[int, float | None]:
    """Check what is the same on every platform. Return the exit code and the measured loudness."""
    _warn_about_parts(args, path, film, settings)
    check_after_render(args.project_dir, film, _output(args, args.chosen))
    if path.name == "film.json":
        _show_fit(path)
    if target is None:
        return 0, None
    with contextlib.suppress(OSError, RuntimeError, ValueError):
        phone.warn(film, phone_sound.measure(film))
    return _report_loudness(film, target)


def _open_film(film: Path) -> None:
    try:
        open_file(film)
    except OSError as error:
        console.warning(f"the film was not opened: {error}")
        return
    console.success(f"opened the film with its default program: {film}")


@console.progress()
def run(args: argparse.Namespace) -> int:
    """Render the film of a project in the chosen languages."""
    first, second = getattr(args, "language", None), getattr(args, "second_language", None)
    if second and not first:
        raise ValueError("--second-language needs --language for the first one")
    with language.chosen(first, second):
        return _run(args)


def _run(args: argparse.Namespace) -> int:
    """Render the film of a project and check it. The exit code is 1 when a check fails."""
    project: Path = args.project_dir
    path = film_file(args)
    out = _output(args, params.choose(args, path))
    if args.max_size is not None and _is_preview(args):
        raise ValueError("--max-size fits only the whole film, remove --from and --to")
    require_type(out, ".mp4")
    auto = args.quality == auto_quality.AUTO
    if auto and _is_preview(args):
        raise ValueError("--quality auto chooses for the whole film, remove --from and --to")
    settings = _settings(args)
    off_target = [] if _is_preview(args) else target_notes(project)
    for problem in (*settings.footage_warnings, *cut_freshness.notes(project), *off_target):
        console.warning(problem)
    console.provide(project=project, film_file=path)
    console.show(f"Settings: {settings}", settings=json_data.render_settings(settings))
    length = None if _is_preview(args) else film_length(project)
    conflicts = film_conflicts(settings.platform, settings.ratio, length)
    conflicts += codec_conflicts(settings.platform, settings.quality.codec)
    for conflict in settings.platform.conflicts(settings.size) + conflicts:
        print(f"Note: {conflict}.")
    spent = 0.0
    if auto:
        settings, spent = auto_quality.choose(args, path, settings)
    started = time.monotonic()
    loudness = make_film(args, path, out, settings)
    auto_quality.report_time(spent, time.monotonic() - started)
    if _is_preview(args):
        print("Note: file size, picture and loudness are checked only for the whole film.")
        code = 0
    else:
        progress.start("checks")
        size_code = report_file_size(out, settings.platform)
        code = max(size_code, check_film(args, path, out, settings, loudness)[0])
        _send_webhooks(args, "check", "failed" if code else "passed", None, time.monotonic() - started)
    if args.open:
        _open_film(out)
    return code


def _render_command(args: argparse.Namespace) -> int:
    """Run ``reels render``. Other commands call ``run``, because they only make MP4 files."""
    if args.part:
        from reelskit.cli import split

        return split.render_part(args)
    return _run_clear(args) if args.transparent else run(args)


@console.progress()
def _run_clear(args: argparse.Namespace) -> int:
    path = film_file(args)
    return _render_clear(args, path, _settings(args))


def _motion_sheet(args: argparse.Namespace, path: Path, out: Path, draw: SheetDrawer | None = None) -> list[float]:
    """Draw the sheet. It needs no frame rate or size, so both are given and the footage is not analysed."""
    shape = ratio.chosen(args)
    spec = motion.load_spec(path, shape, params.given(args))
    times = args.at or [spec.duration * (index + 0.5) / REVIEW_FRAMES for index in range(REVIEW_FRAMES)]
    for time_s in times:
        require_moment(time_s, spec.duration)
    checks.require_renderable(spec)
    platform = resolve(args.project_dir, Choice(spec.fps, "1080p")).platform
    zones = platform.zones_for(shape) if args.zones else None
    draw = draw or motion_render.contact_sheet
    draw(spec, Path.cwd(), times, out, zones, on_animations=animations.report, on_blocked=safe_area.report_blocked)
    return times


def _series_files(out: Path, frames: list[int], fps: int) -> dict[int, Path]:
    out.mkdir(parents=True, exist_ok=True)
    return {frame: out / frame_name(frame, fps) for frame in frames}


def _motion_series(args: argparse.Namespace, path: Path, out: Path) -> dict[float, Path]:
    spec = motion.load_spec(path, ratio.chosen(args), params.given(args))
    frames = series_frames(args.every, spec.duration, spec.fps)
    checks.require_renderable(spec)
    files = {frame / spec.fps: file for frame, file in _series_files(out, frames, spec.fps).items()}
    motion_render.stills(spec, Path.cwd(), files, SIZES["1080p"], on_animations=animations.report)
    return files


def _film_at_render_rate(args: argparse.Namespace, path: Path) -> tuple[film.FilmSpec, Settings]:
    """Load a text film at the frame rate of its render, because it changes only on whole frames."""
    settings = resolve(args.project_dir, Choice(None, "1080p", ratio=args.ratio))
    for problem in settings.footage_warnings:
        console.warning(problem)
    return replace(film.load_spec(path, settings.ratio, params.given(args)), fps=settings.fps), settings


def _film_series(args: argparse.Namespace, path: Path, out: Path) -> dict[float, Path]:
    spec, settings = _film_at_render_rate(args, path)
    frames = series_frames(args.every, spec.duration_s, spec.fps)
    checks.require_renderable(spec)
    checks.warn_about_platform(spec, settings.platform)
    files = _series_files(out, frames, spec.fps)
    sheet.save_frames(spec, Path.cwd(), files)
    return {frame / spec.fps: file for frame, file in files.items()}


def _save_series(args: argparse.Namespace, path: Path, name: str) -> int:
    """Save one picture for every interval into a folder. Pictures of an earlier run are named, never removed."""
    if args.zones:
        raise ValueError("--zones works only with the sheet, remove --every")
    out: Path = args.out or claim_results(args.project_dir) / name
    if out.suffix.lower() == ".png" or (out.exists() and not out.is_dir()):
        raise ValueError(f"--out must be a folder with --every, not '{out.name}'")
    draw = _motion_series if path.name == "motion.json" else _film_series
    files = draw(args, path, out)
    console.provide(times_s=list(files), frame_files=list(files.values()))
    console.success(f"saved {len(files)} frames into the folder: {out}")
    if old := set(out.glob("frame-*s.png")) - set(files.values()):
        console.warning(f"frames of an earlier run are still in {out}: {len(old)}, delete them if you do not need them")
    return 0


def _film_sheet(args: argparse.Namespace, path: Path, out: Path) -> list[float]:
    """Draw the sheet of a text film."""
    spec, settings = _film_at_render_rate(args, path)
    chosen = [frame_at(second, spec.duration_s, spec.fps).first for second in args.at or ()]
    checks.require_renderable(spec)
    checks.warn_about_platform(spec, settings.platform)
    frames = chosen or sheet.review_frames(spec, REVIEW_FRAMES)
    zones = settings.platform.zones_for(settings.ratio) if args.zones else None
    sheet.contact_sheet(spec, Path.cwd(), frames, out, zones)
    return [frame / spec.fps for frame in frames]


def _sheet_name(args: argparse.Namespace, path: Path) -> str:
    return params.named(ratio.named(args.project_dir, "frames", ratio.chosen(args)), params.choose(args, path))


def save_sheet(args: argparse.Namespace, path: Path, draw: SheetDrawer | None = None) -> None:
    """Save the review sheet of the film that a render would make. ``draw`` can keep a browser open for motion.json."""
    out: Path = args.out or claim_results(args.project_dir) / f"{_sheet_name(args, path)}.png"
    require_type(out, ".png")
    times = _motion_sheet(args, path, out, draw) if path.name == "motion.json" else _film_sheet(args, path, out)
    console.provide(times_s=times)
    console.success(f"saved a sheet of {len(times)} frames: {out}")


def explain_zones(args: argparse.Namespace, path: Path) -> None:
    if args.zones:
        platforms.explain(target_platform(read_json(path.with_name("reel.json"))))


def _interface_frames(args: argparse.Namespace, path: Path, folder: Path) -> dict[float, Path]:
    """Draw the moments for ``--interface`` at 1080p into a folder."""
    parts = [(index + 0.5) / interface.MOMENTS for index in range(interface.MOMENTS)]
    if path.name == "motion.json":
        spec = motion.load_spec(path, ratio.chosen(args), params.given(args))
        times = args.at or [spec.duration * part for part in parts]
        for time_s in times:
            require_moment(time_s, spec.duration)
        checks.require_renderable(spec)
        files = {time_s: folder / f"{index}.png" for index, time_s in enumerate(times)}
        motion_render.stills(spec, Path.cwd(), files, SIZES["1080p"], on_animations=animations.report)
        return files
    text, _ = _film_at_render_rate(args, path)
    times = args.at or [text.duration_s * part for part in parts]
    chosen = [frame_at(second, text.duration_s, text.fps).first for second in times]
    checks.require_renderable(text)
    saved = {frame: folder / f"{index}.png" for index, frame in enumerate(chosen)}
    sheet.save_frames(text, Path.cwd(), saved)
    return {frame / text.fps: file for frame, file in saved.items()}


def _frames(args: argparse.Namespace) -> int:
    """Save the review sheet of the film that a render would make, or a series of its frames with ``--every``."""
    path = checks.require_engine_file(args.project_dir)
    if args.video and not args.interface:
        raise ValueError("--video works only with --interface")
    if args.interface:
        interface.require_options(args, ratio.chosen(args))
        return interface.save(args, partial(_interface_frames, args, path))
    if args.every:
        return _save_series(args, path, _sheet_name(args, path))
    explain_zones(args, path)
    save_sheet(args, path)
    history.record("sheet_saved", args.project_dir, type="frames")
    return 0


def _loudness(args: argparse.Namespace) -> int:
    return print_report(args.file, target_of(args.file, args.target))


def _size_limit(text: str) -> int:
    try:
        return size_fit.parse_size(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def add_settings(parser: argparse.ArgumentParser, extra_qualities: tuple[str, ...] = ()) -> None:
    """Add the options that decide how a whole film is rendered."""
    parser.add_argument(
        "--provider", choices=tuple(PROVIDERS), help="engine for film.json only (default: the one set in the file)"
    )
    parser.add_argument("--fps", type=int, choices=FRAME_RATES, help="frame rate (default: project or recommendation)")
    parser.add_argument("--size", choices=tuple(SIZES), help="output size (default: project or recommendation)")
    ratio.add_option(parser)
    qualities = (*QUALITIES, *extra_qualities)
    parser.add_argument("--quality", choices=qualities, help="encoder effort and motion blur density")
    workers = f"browsers for motion.json only (default: {SETTINGS['workers'].built_in})"
    parser.add_argument("--workers", type=positive, help=workers)
    notify.add_option(parser)
    parser.set_defaults(stems=False, stems_name=None, saved_stems=None, open=False, platform=None, codec=None)
    parser.set_defaults(max_size=None, no_metadata=False, no_cache=False, cache_limit=None, encoder="auto", depth=8)
    parser.set_defaults(given=None, values=None, params=None, chosen=Chosen())


def add_metadata_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--no-metadata", action="store_true", help="write no title, tags or chapters into the film file"
    )


def add_sheet_options(parser: argparse.ArgumentParser, series: bool = False) -> None:
    """Add the options that decide what a review sheet shows, with ``series`` also ``--every``."""
    parser.add_argument("project_dir", type=Path)
    moments = parser.add_mutually_exclusive_group()
    moments.add_argument("--at", type=float, nargs="+", metavar="SECOND", help="exact moments of the film")
    if series:
        moments.add_argument(
            "--every", type=interval, metavar="SECONDS", help="save one PNG file every so many seconds, such as 1s"
        )
    ratio.add_option(parser)
    parser.add_argument("--zones", action="store_true", help="shade what the platform covers and the side margins")
    out_help = "PNG file, or a folder with --every (default: out/frames.png or out/frames/)"
    parser.add_argument("--out", type=Path, help=out_help if series else "PNG file (default: out/frames.png)")
    params.add_options(parser)


def register(commands: Commands) -> None:
    render = commands.add_parser("render", help="render data/motion.json or data/film.json to MP4")
    render.add_argument("project_dir", type=Path)
    add_settings(render, (auto_quality.AUTO,))
    render.add_argument("--language", metavar="CODE", help="use data/texts.CODE.json and data/captions.CODE.json")
    render.add_argument("--second-language", metavar="CODE", help="show the texts of this language under the first")
    render.add_argument("--codec", choices=CODECS, help="video format (default: codec in reel.json, or h264)")
    depth = "bits per color channel; 10 needs --codec hevc or av1 and also saves an 8-bit H.264 copy"
    render.add_argument("--depth", type=int, choices=(8, 10), default=8, help=depth)
    render.add_argument("--out", type=Path, help="output MP4 file, or with --transparent .mov, .webm or a folder")
    render.add_argument(
        "--transparent",
        action="store_true",
        help="render motion.json without a background, to lay over another video: .mov (default), .webm or PNG files",
    )
    render.add_argument("--skip-loudness", action="store_true", help="do not measure loudness after the render")
    render.add_argument(
        "--skip-picture-check", action="store_true", help="do not look for black, frozen and silent parts"
    )
    render.add_argument("--from", dest="start", type=float, metavar="SECOND", help="render a preview from this moment")
    render.add_argument("--to", dest="end", type=float, metavar="SECOND", help="render a preview up to this moment")
    render.add_argument(
        "--keep", action="store_true", default=None, help="also save the film as a version, see reels versions"
    )
    render.add_argument(
        "--max-size", type=_size_limit, metavar="SIZE", help="encode the film to fit in this size, such as 25MB"
    )
    add_metadata_option(render)
    render.add_argument("--stems", action="store_true", help=stems.HELP)
    render.add_argument(
        "--encoder",
        choices=hardware.CHOICES,
        help="who encodes H.264 (default: auto, the graphics card for whole drafts when it works, else the processor)",
    )
    render.add_argument("--part", metavar="NUMBER/COUNT", help="draw only one part of motion.json, such as 2/5")
    render.add_argument("--no-cache", action="store_true", help="draw every frame of motion.json again")
    render.add_argument(
        "--cache-limit", type=_size_limit, metavar="SIZE", help="size limit of work/.cache/render (default: 2GB)"
    )
    render.add_argument("--open", action="store_true", help="open the finished film with the default video player")
    params.add_options(render)
    render.set_defaults(handler=notify.notified(_render_command))

    frames = commands.add_parser("frames", help="save a review sheet with frames of the film")
    add_sheet_options(frames, series=True)
    frames.add_argument(
        "--interface", choices=tuple(INTERFACES), help="show the film under a neutral interface of this platform"
    )
    frames.add_argument("--video", action="store_true", help="with --interface, also save a short film of it")
    frames.set_defaults(handler=_frames)

    loudness = commands.add_parser("loudness", help="measure the loudness and peaks of a finished file (needs ffmpeg)")
    loudness.add_argument("file", type=Path)
    loudness.add_argument(
        "--target", type=float, help=f"loudness in LUFS (default: the target of its project, or {TARGET_LUFS:g})"
    )
    loudness.set_defaults(handler=_loudness)
