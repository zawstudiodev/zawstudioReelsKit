from __future__ import annotations

import asyncio
import contextlib
import importlib.util
import queue
import shutil
import subprocess
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from functools import partial
from pathlib import Path
from typing import Any, BinaryIO, cast
from urllib.parse import quote

from reelskit import progress
from reelskit.delivery.encoding import COLOR_TAGS, video_arguments, video_filter
from reelskit.delivery.output import replacing
from reelskit.delivery.profiles import QUALITIES, SIZES, Quality, Size, Zones
from reelskit.delivery.sheet import sheet_filter
from reelskit.delivery.timing import Span
from reelskit.film.soundtrack import SoundReport, Track
from reelskit.film.stabilize import SteadyReport
from reelskit.motion import audio_data
from reelskit.motion.animations import AnimationReport, Animations, joined
from reelskit.motion.camera import Camera, FilmBrowser, MotionError
from reelskit.motion.caption_places import BlockedReport
from reelskit.motion.clips import ClipPictures, shown_moments
from reelskit.motion.cue_labels import strip_filter
from reelskit.motion.cue_sound import save_cue_sound
from reelskit.motion.render_cache import RenderCache
from reelskit.motion.score import level_score, load_score
from reelskit.motion.server import FilmServer, serve
from reelskit.motion.spec import MotionSpec
from reelskit.sound.cues import Cue, warn, warn_about_late
from reelskit.work_folder import shielded, work_folder

PACKAGES = ("numpy", "scipy", "playwright")
PACKAGES_FIX = 'python -m pip install -e ".[motion]"'
CHUNK_FRAMES = 24
POLL_S = 0.1
INTERRUPT_GRACE_S = 0.5
STOP_LIMIT_S = 3.0
JOINING_SHARE = 0.3
CLEAR_FRAMES = "%06d.png"
CLEAR_CODECS = {
    ".mov": (
        "yuva444p10le",
        ("-c:v", "prores_ks", "-profile:v", "4444", "-alpha_bits", "16", "-vendor", "apl0"),
        ("-c:a", "pcm_s16le", "-ar", "48000"),
    ),
    ".webm": (
        "yuva420p",
        ("-c:v", "libvpx-vp9", "-b:v", "0", "-crf", "24", "-row-mt", "1"),
        ("-c:a", "libopus", "-b:a", "192k"),
    ),
}
FFMPEG = ["ffmpeg", "-v", "error", "-y"]

type LengthReport = Callable[[float | None], None]
type Inspection[T] = Callable[[Camera], T]
type ReuseReport = Callable[[int, int], None]


def _await_interrupt() -> None:
    """Ctrl+C also ends ffmpeg and the browsers, so their failure can be seen before the interrupt that explains it."""
    time.sleep(INTERRUPT_GRACE_S)


@contextlib.contextmanager
def _ffmpeg(
    command: list[str], stdin: int | None = None, folder: Path | None = None
) -> Iterator[subprocess.Popen[bytes]]:
    """Run ffmpeg. An error or a stop in the block ends the process first, so it holds no file afterwards."""
    with (
        progress.read_frames() as output,
        subprocess.Popen(command, stdin=stdin, stdout=output, stderr=subprocess.PIPE, cwd=folder) as process,
    ):
        try:
            yield process
        except BaseException:
            with shielded():
                process.kill()
                process.wait()
                if process.stdin is not None:
                    with contextlib.suppress(OSError):
                        process.stdin.close()
            raise


def _errors(
    process: subprocess.Popen[bytes], data: bytes | None = None, check: Callable[[], None] = lambda: None
) -> str:
    """Wait for ffmpeg and return its messages. Short steps, because Windows cannot interrupt one long wait."""
    while True:
        try:
            _, errors = process.communicate(data, timeout=POLL_S)
            return errors.decode("utf-8", "replace").strip()[-1500:]
        except subprocess.TimeoutExpired:
            data = None
            check()


def _run(
    command: list[str],
    data: bytes | None = None,
    check: Callable[[], None] = lambda: None,
    folder: Path | None = None,
) -> None:
    with _ffmpeg(command, stdin=None if data is None else subprocess.PIPE, folder=folder) as process:
        errors = _errors(process, data, check)
    if process.returncode != 0:
        _await_interrupt()
        raise MotionError(f"ffmpeg failed: {errors}" if errors else "ffmpeg failed")


def packages_fix(extra: str = "motion") -> str:
    root = Path.cwd().resolve()
    if (root / "pyproject.toml").is_file() and Path(__file__).resolve() == root / "src/reelskit/motion/render.py":
        return PACKAGES_FIX.replace("motion", extra)
    return f'python -m pip install "zawstudioReelsKit[{extra}]"'


def _require_tools() -> None:
    missing = [name for name in PACKAGES if importlib.util.find_spec(name) is None]
    if missing:
        raise MotionError(f"missing packages: {', '.join(missing)}. Run: {packages_fix()}")
    if shutil.which("ffmpeg") is None:
        raise MotionError("ffmpeg was not found in PATH")


def _page_url(base: str, spec: MotionSpec) -> str:
    """Return the address of the film page. Signs such as ``#`` and ``%`` in a folder name have a meaning in a URL."""
    return f"{base}/{quote(Path(spec.page).as_posix())}"


class _Stop:
    """Stop signal for the workers. Each one gets it as KeyboardInterrupt, as if Ctrl+C had reached its own thread."""

    def __init__(self) -> None:
        self._requested = threading.Event()
        self._loops: set[asyncio.AbstractEventLoop] = set()

    def request(self) -> None:
        self._requested.set()
        for loop in tuple(self._loops):
            with contextlib.suppress(RuntimeError):
                loop.call_soon_threadsafe(self._interrupt, loop)

    def check(self) -> None:
        if self._requested.is_set():
            raise KeyboardInterrupt

    @contextlib.contextmanager
    def reaching(self, loop: asyncio.AbstractEventLoop) -> Iterator[None]:
        """Let the signal also end a wait for the browser, because a slow page can hold it for a long time."""
        self._loops.add(loop)
        try:
            self.check()
            yield
        finally:
            self._loops.discard(loop)

    def _interrupt(self, loop: asyncio.AbstractEventLoop) -> None:
        if loop in self._loops:
            raise KeyboardInterrupt


def _supervise(threads: list[threading.Thread], stop: _Stop) -> None:
    """Wait for the workers. An interrupt of the wait stops them and lets them close their files and browsers first."""
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            while thread.is_alive():
                thread.join(POLL_S)
    finally:
        with shielded():
            stop.request()
            deadline = time.monotonic() + STOP_LIMIT_S
            for thread in threads:
                if thread.is_alive():
                    thread.join(max(0.0, deadline - time.monotonic()))


def _chunk_command(spec: MotionSpec, frames: range, target: Path, clear: bool) -> list[str]:
    """Return the command that averages the shutter samples of a chunk into a segment, or into PNG frames.

    Clear pixels hold no color, so their samples are averaged premultiplied, or edges in motion would turn dark.
    """
    count = spec.samples
    blend = f"tmix=frames={count},select='eq(mod(n,{count}),{count - 1})'," if count > 1 else ""
    if clear and blend:
        blend = f"format=gbrap,premultiply=inplace=1,{blend}unpremultiply=inplace=1,"
    pictures = "png" if clear else "mjpeg"
    command = [*FFMPEG, "-f", "image2pipe", "-c:v", pictures, "-framerate", str(spec.fps), "-i", "-"]
    command += ["-vf", f"{blend}setpts=N/({spec.fps}*TB),format={'rgba' if clear else 'yuv444p'}"]
    command += ["-fps_mode", "passthrough"]
    if clear:
        return [*command, "-c:v", "png", "-start_number", str(frames.start), CLEAR_FRAMES]
    return [*command, "-c:v", "libx264", "-preset", "ultrafast", "-crf", "6", str(target)]


def _encode_chunk(
    camera: Camera, frames: range, spec: MotionSpec, target: Path, stop: _Stop, clear: bool = False
) -> None:
    """Capture a run of frames and average their shutter samples into a near-lossless segment.

    When ffmpeg ends early, the pipe breaks. The capture then stops and the message of ffmpeg is the one to show.
    """
    command = _chunk_command(spec, frames, target, clear)
    with _ffmpeg(command, stdin=subprocess.PIPE, folder=target.parent if clear else None) as process:
        pipe = cast(BinaryIO, process.stdin)
        for frame in frames:
            stop.check()
            samples = b"".join(camera.expose(spec.sample_times(frame)))
            try:
                pipe.write(samples)
            except OSError:
                break
            progress.advance()
        errors = _errors(process, check=stop.check)
    if process.returncode != 0:
        raise MotionError(f"ffmpeg failed: {errors}")


def _show_moment_before(camera: Camera, frame: int, spec: MotionSpec) -> None:
    """Draw the last moment before a part. Only a browser that saw an animation run notices that it was paused."""
    camera.expose(spec.sample_times(frame - 1)[-1:])


def _segment_list(folder: Path, segments: list[Path]) -> Path:
    """List the segments for the concat demuxer by name, so quotes and letters in the folder path don't matter.

    ffmpeg reads the names relative to the list, and the segments are in the same folder.
    """
    listing = folder / "segments.txt"
    listing.write_text("".join(f"file '{segment.name}'\n" for segment in segments), encoding="utf-8")
    return listing


def _capture(
    spec: MotionSpec,
    frames: range,
    root: Path,
    folder: Path,
    workers: int,
    scale: float,
    out: Path,
    on_length: LengthReport | None = None,
    on_steady: SteadyReport | None = None,
    inspect: Inspection[None] | None = None,
    on_animations: AnimationReport | None = None,
    clear: bool = False,
    cache: RenderCache | None = None,
    on_reuse: ReuseReport | None = None,
    sound: Mapping[str, object] | None = None,
) -> list[Path]:
    """Render the frames with several browsers that pull small chunks from a shared queue.

    The browser that draws the first frame reports the length of the page before it starts. The first browser without
    frames left does the inspection, while the others still draw. The animations are reported after the last frame.
    """
    from playwright.sync_api import sync_playwright

    chunks = [frames[start : start + CHUNK_FRAMES] for start in range(0, len(frames), CHUNK_FRAMES)]
    targets = [folder / f"{chunk.start:06d}.mp4" for chunk in chunks]
    if cache is not None:
        cache.include({"scale": scale})
    missing = [
        (chunk, target)
        for chunk, target in zip(chunks, targets, strict=True)
        if cache is None or not cache.fetch(chunk, target)
    ]
    jobs: queue.SimpleQueue[tuple[range, Path]] = queue.SimpleQueue()
    for job in missing:
        jobs.put(job)
    first_drawn = missing[0][0].start if missing else None
    if cache is not None:
        drawn = {chunk.start for chunk, _ in missing}
        for _ in (frame for chunk in chunks if chunk.start not in drawn for frame in chunk):
            progress.advance()
        if on_reuse is not None:
            on_reuse(len(chunks) - len(missing), len(chunks))
    inspections: queue.SimpleQueue[Inspection[None]] = queue.SimpleQueue()
    if inspect is not None:
        inspections.put(inspect)
    animations: list[Animations] = []
    failures: list[Exception] = []
    stop = _Stop()

    def work(url: str) -> None:
        try:
            with sync_playwright() as playwright, stop.reaching(asyncio.get_running_loop()):
                camera = Camera(playwright, url, spec, scale, clips.prepare)
                if sound is None:
                    camera.listen = lambda cues: heard(spec, root, cues)
                elif sound:
                    camera.hear(sound)
                if clear:
                    camera.clear_background()
                with contextlib.suppress(queue.Empty):
                    while True:
                        chunk, target = jobs.get_nowait()
                        if on_length is not None and chunk.start == first_drawn:
                            on_length(camera.film_length())
                        if chunk.start > 0:
                            _show_moment_before(camera, chunk.start, spec)
                        _encode_chunk(camera, chunk, spec, target, stop, clear)
                        if cache is not None:
                            cache.keep(chunk, target)
                with contextlib.suppress(queue.Empty):
                    inspections.get_nowait()(camera)
                animations.append(camera.animations())
                camera.close()
        except KeyboardInterrupt:
            return
        except Exception as error:
            failures.append(error)
            stop.request()

    times = shown_moments(spec, range(max(frames.start - 1, 0), frames.stop))
    pictures = _clip_pictures(spec, root, scale, times, stop.check, out, on_steady)
    with serve(root, spec) as base, pictures as clips:
        url = _page_url(base, spec)
        _supervise([threading.Thread(target=work, args=(url,), daemon=True) for _ in range(workers)], stop)
        if failures:
            _await_interrupt()
            raise MotionError(str(failures[0])) from failures[0]
    if on_animations is not None:
        on_animations(joined(animations))
    return targets


@contextlib.contextmanager
def _clip_folder(cache: Path) -> Iterator[str]:
    """Folder for the clip pictures of one render. The cache around it goes too, unless another render uses it."""
    cache.mkdir(parents=True, exist_ok=True)
    try:
        with work_folder(parent=cache) as folder:
            yield str(folder)
    finally:
        with contextlib.suppress(OSError):
            cache.rmdir()
            cache.parent.rmdir()


@contextlib.contextmanager
def _clip_pictures(
    spec: MotionSpec,
    root: Path,
    scale: float,
    times: Sequence[float],
    check: Callable[[], None] = lambda: None,
    out: Path | None = None,
    on_steady: SteadyReport | None = None,
) -> Iterator[ClipPictures]:
    """Pictures of the video clips. A film without clips creates no folder and starts no ffmpeg here."""
    with contextlib.ExitStack() as folders:
        yield ClipPictures(
            spec,
            root,
            scale,
            times,
            run=lambda arguments, folder: _run([*FFMPEG, *arguments], check=check, folder=folder),
            open_folder=lambda cache: folders.enter_context(_clip_folder(cache)),
            check=check,
            out=out,
            on_steady=on_steady,
        )


def compose_score(spec: MotionSpec, root: Path, target: Path, cues: Sequence[Cue] = ()) -> Path | None:
    track = compose_track(spec, root, target, cues)
    return None if track is None else track.file


def compose_track(spec: MotionSpec, root: Path, target: Path, cues: Sequence[Cue] = ()) -> Track | None:
    """Save the sound of the film: its score, which can take the cues of the page, or the cues alone.

    One finished sound keeps the loudness that ``compose()`` gave it, unless the project chose a target. The kit mixes
    a dictionary itself, so its sum always gets a target.
    """
    warn_about_late(cues, spec.duration)
    if spec.score is None:
        return save_cue_sound(cues, spec, target)
    from reelskit.motion.score_tracks import save_mix
    from reelskit.sound.mix import write_wav

    score = load_score(root / spec.score, spec.score)
    if cues and not score.takes_cues:
        warn(f"the sounds of cue() in the film page are not heard, write compose(cues) in {spec.score} to get them")
    sound, level = score.sound(cues), spec.chosen_lufs
    try:
        if isinstance(sound, Mapping):
            return save_mix(sound, spec.duration, spec.lufs, target)
        composed = write_wav(target if level is None else target.with_stem(f"{target.stem}-composed"), sound)
    except (TypeError, ValueError) as error:
        raise ValueError(f"compose() in {spec.score} returns no usable sound: {error}") from None
    return Track(composed if level is None else level_score(composed, spec.duration, level, target), "anull")


def heard(spec: MotionSpec, root: Path, cues: Sequence[Cue] = ()) -> dict[str, object]:
    """Measure the sound of a film for its page. A film without sound gets no values, so the page reads zeros."""
    with work_folder() as folder:
        track = compose_track(spec, root, folder / "score.wav", cues)
        return {} if track is None else audio_data.measure_file(track.file, spec.fps, spec.duration)


def prepare_sound(spec: MotionSpec, root: Path, folder: Path) -> tuple[Track | None, dict[str, object]]:
    """Compose the soundtrack into ``folder`` and measure what the page may read of it."""
    audio = compose_track(spec, root, folder / "score.wav", read_cues(spec, root))
    return audio, {} if audio is None else audio_data.measure_file(audio.file, spec.fps, spec.duration)


def render(
    spec: MotionSpec,
    root: Path,
    out: Path,
    *,
    size: Size = SIZES["1080p"],
    quality: Quality = QUALITIES["standard"],
    workers: int = 6,
    span: Span | None = None,
    on_length: LengthReport | None = None,
    on_steady: SteadyReport | None = None,
    inspect: Inspection[None] | None = None,
    on_sound: SoundReport | None = None,
    on_animations: AnimationReport | None = None,
    cache: RenderCache | None = None,
    on_reuse: ReuseReport | None = None,
    prepared: tuple[Track | None, dict[str, object]] | None = None,
) -> Path:
    """Render the animated film, or one span of it, with its soundtrack to a social-ready MP4."""
    _require_tools()
    span = span or Span(0, spec.frames, spec.fps)
    with replacing(out) as target, work_folder() as folder:
        progress.start("sound")
        audio, sound = prepared or prepare_sound(spec, root, folder)
        if on_sound is not None:
            on_sound(audio)
        if sound:
            audio_data.save(sound, out.parent)
        progress.start("frames", len(span.frames), later=JOINING_SHARE / spec.samples)
        if cache is not None and sound:
            cache.include(sound)
        capture = partial(
            _capture,
            spec,
            span.frames,
            root,
            folder,
            workers,
            size.scale,
            out,
            on_length,
            on_steady,
            inspect,
            on_animations,
            sound=sound,
        )
        segments = capture() if cache is None else capture(cache=cache, on_reuse=on_reuse)
        if cache is not None:
            cache.trim()
        _finish(spec, span, folder, segments, audio, size, quality, target)
    return out


def _finish(
    spec: MotionSpec,
    span: Span,
    folder: Path,
    segments: list[Path],
    audio: Track | None,
    size: Size,
    quality: Quality,
    target: Path,
) -> None:
    """Encode the segments of the frames, with the sound, to the final film."""
    progress.start("joining", len(span.frames))
    command = [*FFMPEG, "-f", "concat", "-safe", "0", "-i", str(_segment_list(folder, segments))]
    if audio is not None:
        command += ["-ss", f"{span.start:.6f}", "-i", str(audio.file)]
        command += ["-c:a", "aac", "-b:a", "320k", "-ar", "48000"]
    picture = f"{video_filter(size.width, size.height)},{progress.FRAME_FILTER}"
    command += ["-vf", picture, *video_arguments(spec.fps, size, quality)]
    command += ["-t", f"{span.duration:.6f}", "-movflags", "+faststart", str(target)]
    _run(command)


def render_segments(
    spec: MotionSpec,
    root: Path,
    span: Span,
    target: Path,
    size: Size,
    workers: int,
    cache: RenderCache | None = None,
) -> None:
    """Draw the frames of one span into one video without sound, as they are before the final encode."""
    _require_tools()
    with work_folder() as folder:
        sound = None
        if cache is not None:
            sound = heard(spec, root, read_cues(spec, root))
            cache.include(sound)
        progress.start("frames", len(span.frames), later=JOINING_SHARE / spec.samples)
        segments = _capture(spec, span.frames, root, folder, workers, size.scale, target, cache=cache, sound=sound)
        if cache is not None:
            cache.trim()
        command = [*FFMPEG, "-f", "concat", "-safe", "0", "-i", str(_segment_list(folder, segments))]
        _run([*command, "-c", "copy", str(target)])


def join_segments(
    spec: MotionSpec, root: Path, segments: Sequence[Path], out: Path, size: Size, quality: Quality
) -> Path:
    """Join videos from ``render_segments`` that cover the whole film, with its soundtrack."""
    _require_tools()
    span = Span(0, spec.frames, spec.fps)
    with replacing(out) as target, work_folder() as folder:
        progress.start("sound")
        audio = compose_track(spec, root, folder / "score.wav", read_cues(spec, root))
        copies = [folder / f"{number:06d}.mp4" for number in range(len(segments))]
        for source, copy in zip(segments, copies, strict=True):
            shutil.copyfile(source, copy)
        _finish(spec, span, folder, copies, audio, size, quality, target)
    return out


def browser_version() -> str:
    _require_tools()
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        version: str = browser.version
        browser.close()
    return version


def _join_clear(spec: MotionSpec, span: Span, folder: Path, audio: Track | None, size: Size, target: Path) -> None:
    """Join the PNG frames into a video that keeps their alpha, with the sound of the film."""
    pixels, video, sound = CLEAR_CODECS[target.suffix.lower()]
    command = [*FFMPEG, "-framerate", str(spec.fps), "-start_number", str(span.frames.start), "-i", CLEAR_FRAMES]
    if audio is not None:
        command += ["-ss", f"{span.start:.6f}", "-i", str(audio.file.resolve()), *sound]
    picture = f"scale={size.width}:{size.height}:out_color_matrix=bt709:out_range=tv,format={pixels},{COLOR_TAGS}"
    command += ["-vf", f"{picture},{progress.FRAME_FILTER}", *video, "-t", f"{span.duration:.6f}", str(target)]
    _run(command, folder=folder)


def render_clear(
    spec: MotionSpec,
    root: Path,
    out: Path,
    *,
    size: Size = SIZES["1080p"],
    workers: int = 6,
    span: Span | None = None,
    on_steady: SteadyReport | None = None,
    on_animations: AnimationReport | None = None,
) -> Path:
    """Render the film without a background: a .mov or .webm file with alpha, or a folder of PNG frames."""
    _require_tools()
    span = span or Span(0, spec.frames, spec.fps)
    with work_folder() as folder:
        progress.start("frames", len(span.frames), later=JOINING_SHARE / spec.samples)
        _capture(
            spec,
            span.frames,
            root,
            folder,
            workers,
            size.scale,
            out,
            on_steady=on_steady,
            on_animations=on_animations,
            clear=True,
        )
        if not out.suffix:
            out.mkdir(parents=True, exist_ok=True)
            for number, frame in enumerate(span.frames):
                shutil.move(folder / (CLEAR_FRAMES % frame), out / f"frame_{number:06d}.png")
            return out
        progress.start("sound")
        audio = compose_track(spec, root, folder / "score.wav", read_cues(spec, root))
        progress.start("joining", len(span.frames))
        with replacing(out) as target:
            _join_clear(spec, span, folder, audio, size, target)
    return out


def still(spec: MotionSpec, root: Path, second: float, out: Path, size: Size) -> Path:
    """Save one moment of the film as PNG at the output size, without motion blur."""
    stills(spec, root, {second: out}, size)
    return out


def stills(
    spec: MotionSpec, root: Path, files: Mapping[float, Path], size: Size, on_animations: AnimationReport | None = None
) -> None:
    """Save each moment to its file as PNG at the output size, without motion blur. The browser starts once."""
    _require_tools()
    from playwright.sync_api import sync_playwright

    pictures = _clip_pictures(spec, root, size.scale, list(files))
    with serve(root, spec) as base, pictures as clips, sync_playwright() as playwright:
        camera = Camera(playwright, _page_url(base, spec), spec, size.scale, clips.prepare)
        camera.listen = lambda cues: heard(spec, root, cues)
        for second, out in files.items():
            out.write_bytes(camera.photograph(second))
        animations = camera.animations()
        camera.close()
    if on_animations is not None:
        on_animations(animations)


def drawn_in(spec: MotionSpec, root: Path, orders: Sequence[Sequence[float]], scale: float) -> list[dict[float, bytes]]:
    """Draw the moments of each order as PNG pictures, each order in a new browser."""
    _require_tools()
    from playwright.sync_api import sync_playwright

    drawn = []
    pictures = _clip_pictures(spec, root, scale, sorted({second for order in orders for second in order}))
    with serve(root, spec) as base, pictures as clips, sync_playwright() as playwright:
        for order in orders:
            camera = Camera(playwright, _page_url(base, spec), spec, scale, clips.prepare)
            camera.listen = lambda cues: heard(spec, root, cues)
            drawn.append({second: camera.photograph(second) for second in order})
            camera.close()
    return drawn


def shots(spec: MotionSpec, root: Path, times: list[float]) -> list[bytes]:
    """Capture chosen moments as JPEG pictures at the layout size, without motion blur."""
    _require_tools()
    from playwright.sync_api import sync_playwright

    pictures = _clip_pictures(spec, root, 1.0, times)
    with serve(root, spec) as base, pictures as clips, sync_playwright() as playwright:
        camera = Camera(playwright, _page_url(base, spec), spec, cut_clips=clips.prepare)
        camera.listen = lambda cues: heard(spec, root, cues)
        found = [camera.shoot(time) for time in times]
        camera.close()
    return found


def survey[T](spec: MotionSpec, root: Path, inspect: Inspection[T]) -> T:
    """Open the page only for an inspection and return its result.

    The video clips take their place at each moment, but no picture is cut, because nobody sees the page.
    """
    _require_tools()
    from playwright.sync_api import sync_playwright

    with serve(root, spec) as base, sync_playwright() as playwright:
        camera = Camera(playwright, _page_url(base, spec), spec, cut_clips=lambda _: "")
        result = inspect(camera)
        camera.close()
    return result


def read_cues(spec: MotionSpec, root: Path) -> tuple[Cue, ...]:
    """Open the page only for the sounds that it asks for."""
    return survey(spec, root, Camera.cues)


class Sheets:
    """Draws review sheets. The browser stays open between them, and every sheet gets a new page.

    A page that is only loaded again would show the old film, because the browser keeps its files.
    """

    def __init__(self, playwright: Any) -> None:
        self._playwright = playwright
        self._server: FilmServer | None = None
        self._browser: FilmBrowser | None = None

    def _open(self, spec: MotionSpec, root: Path) -> tuple[str, FilmBrowser]:
        """Return the address of the page and the browser for it, a new one only when the film needs that."""
        if self._server is None:
            self._server = FilmServer(root, spec)
        else:
            self._server.show(root, spec)
        url = _page_url(self._server.address, spec)
        if self._browser is None or not self._browser.fits(spec):
            if self._browser is not None:
                self._browser.close()
            self._browser = FilmBrowser(self._playwright, url, spec.allow_network)
        return url, self._browser

    def _shoot(
        self, spec: MotionSpec, root: Path, times: Sequence[float], check: Callable[[], None]
    ) -> tuple[list[bytes], tuple[Cue, ...], Animations, list[tuple[float, float]]]:
        url, browser = self._open(spec, root)
        with _clip_pictures(spec, root, 1.0, times, check) as clips:
            camera = Camera(self._playwright, url, spec, cut_clips=clips.prepare, browser=browser)
            shots: list[bytes] = []
            camera.listen = lambda cues: heard(spec, root, cues)
            try:
                camera.mark_blocked_captions()
                for time_s in times:
                    check()
                    shots.append(camera.shoot(time_s))
                cues, animations = camera.cues(), camera.animations()
                blocked = camera.blocked_captions()
            except BaseException:
                with shielded(), contextlib.suppress(Exception):
                    camera.leave()
                raise
            camera.close()
        return shots, cues, animations, blocked

    def draw(
        self,
        spec: MotionSpec,
        root: Path,
        times: Sequence[float],
        out: Path,
        zones: Zones | None = None,
        *,
        columns: int = 6,
        on_animations: AnimationReport | None = None,
        check: Callable[[], None] = lambda: None,
        on_blocked: BlockedReport | None = None,
    ) -> Path:
        """Capture chosen moments without motion blur and tile them into one review image, with ``zones`` shaded.

        The names and times of the cues stand under the pictures. ``check`` runs before each picture and can raise.
        """
        out.parent.mkdir(parents=True, exist_ok=True)
        shots, cues, animations, blocked = self._shoot(spec, root, times, check)
        if on_blocked is not None:
            on_blocked(blocked)
        if on_animations is not None:
            on_animations(animations)
        with work_folder() as folder:
            tiles = sheet_filter(len(times), zones, columns, strip_filter(cues, times, spec, folder))
            command = [*FFMPEG, "-f", "image2pipe", "-c:v", "mjpeg", "-i", "-", "-vf", tiles, "-frames:v", "1"]
            _run([*command, str(out.absolute())], b"".join(shots), folder=folder)
        return out

    def close(self) -> None:
        """Close everything without an error of its own, because Ctrl+C can have ended the browser before."""
        with shielded():
            if self._browser is not None:
                with contextlib.suppress(Exception):
                    self._browser.close()
            if self._server is not None:
                self._server.close()


@contextlib.contextmanager
def open_sheets() -> Iterator[Sheets]:
    _require_tools()
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        sheets = Sheets(playwright)
        try:
            yield sheets
        finally:
            sheets.close()


def contact_sheet(
    spec: MotionSpec,
    root: Path,
    times: list[float],
    out: Path,
    zones: Zones | None = None,
    columns: int = 6,
    on_animations: AnimationReport | None = None,
    on_blocked: BlockedReport | None = None,
) -> Path:
    """Draw one review sheet, see ``Sheets.draw``."""
    with open_sheets() as sheets:
        return sheets.draw(
            spec, root, times, out, zones, columns=columns, on_animations=on_animations, on_blocked=on_blocked
        )
