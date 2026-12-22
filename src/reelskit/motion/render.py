from __future__ import annotations

import contextlib
import importlib.util
import math
import queue
import runpy
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import BinaryIO, cast

from reelskit.delivery.encoding import video_arguments
from reelskit.delivery.profiles import QUALITIES, SIZES, Quality, Size
from reelskit.motion.camera import Camera, MotionError
from reelskit.motion.server import serve
from reelskit.motion.spec import MotionSpec

CHUNK_FRAMES = 24
FFMPEG = ["ffmpeg", "-v", "error", "-y"]


def _run(command: list[str], data: bytes | None = None) -> None:
    result = subprocess.run(command, input=data, capture_output=True, check=False)
    if result.returncode != 0:
        raise MotionError(result.stderr.decode("utf-8", "replace").strip()[-1500:] or "ffmpeg failed")


def _require_tools() -> None:
    missing = [name for name in ("numpy", "scipy", "playwright") if importlib.util.find_spec(name) is None]
    if missing:
        raise MotionError(f"missing packages: {', '.join(missing)}. Run: pip install -e .[motion]")
    if shutil.which("ffmpeg") is None:
        raise MotionError("ffmpeg was not found in PATH")


def _encode_chunk(camera: Camera, frames: range, spec: MotionSpec, target: Path) -> None:
    """Capture a run of frames and average their shutter samples into a near-lossless segment."""
    count = spec.samples
    blend = f"tmix=frames={count},select='eq(mod(n,{count}),{count - 1})'," if count > 1 else ""
    command = [*FFMPEG, "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", str(spec.fps), "-i", "-"]
    command += ["-vf", f"{blend}setpts=N/({spec.fps}*TB),format=yuv444p", "-fps_mode", "passthrough"]
    command += ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "6", str(target)]
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    pipe = cast(BinaryIO, process.stdin)
    with contextlib.suppress(BrokenPipeError):
        for frame in frames:
            pipe.write(b"".join(camera.expose(spec.sample_times(frame))))
    _, errors = process.communicate()
    if process.returncode != 0:
        raise MotionError(errors.decode("utf-8", "replace")[-1500:])


def _capture(spec: MotionSpec, root: Path, folder: Path, workers: int, scale: float) -> list[Path]:
    """Render all frames with several browsers that pull small chunks from a shared queue."""
    from playwright.sync_api import sync_playwright

    starts = range(0, spec.frames, CHUNK_FRAMES)
    targets = [folder / f"{start:06d}.mp4" for start in starts]
    jobs: queue.SimpleQueue[tuple[int, Path]] = queue.SimpleQueue()
    for job in zip(starts, targets, strict=True):
        jobs.put(job)
    failures: list[Exception] = []

    def work(url: str) -> None:
        try:
            with sync_playwright() as playwright:
                camera = Camera(playwright, url, spec, scale)
                with contextlib.suppress(queue.Empty):
                    while not failures:
                        start, target = jobs.get_nowait()
                        _encode_chunk(camera, range(start, min(start + CHUNK_FRAMES, spec.frames)), spec, target)
                camera.close()
        except Exception as error:
            failures.append(error)

    with serve(root) as base:
        threads = [threading.Thread(target=work, args=(f"{base}/{spec.page}",)) for _ in range(workers)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    if failures:
        raise MotionError(str(failures[0])) from failures[0]
    return targets


def _compose_score(spec: MotionSpec, root: Path, target: Path) -> Path | None:
    if spec.score is None:
        return None
    from reelskit.sound.mix import write_wav

    return write_wav(target, runpy.run_path(str(root / spec.score))["compose"]())


def render(
    spec: MotionSpec,
    root: Path,
    out: Path,
    *,
    size: Size = SIZES["1080p"],
    quality: Quality = QUALITIES["standard"],
    workers: int = 6,
) -> Path:
    """Render the animated film with its soundtrack to a social-ready MP4."""
    _require_tools()
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="reels-") as temporary:
        folder = Path(temporary)
        audio = _compose_score(spec, root, folder / "score.wav")
        segments = _capture(spec, root, folder, workers, size.scale)
        listing = folder / "segments.txt"
        listing.write_text("".join(f"file '{segment.as_posix()}'\n" for segment in segments), encoding="utf-8")
        command = [*FFMPEG, "-f", "concat", "-safe", "0", "-i", str(listing)]
        if audio is not None:
            command += ["-i", str(audio), "-c:a", "aac", "-b:a", "320k", "-ar", "48000"]
        picture = f"scale={size.width}:{size.height}:out_color_matrix=bt709:out_range=tv,format=yuv420p"
        command += ["-vf", picture, *video_arguments(spec.fps, size, quality)]
        command += ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
        command += ["-t", str(spec.duration), "-movflags", "+faststart", str(out)]
        _run(command)
    return out


def contact_sheet(spec: MotionSpec, root: Path, times: list[float], out: Path, columns: int = 6) -> Path:
    """Capture chosen moments without motion blur and tile them into one review image."""
    _require_tools()
    from playwright.sync_api import sync_playwright

    out.parent.mkdir(parents=True, exist_ok=True)
    with serve(root) as base, sync_playwright() as playwright:
        camera = Camera(playwright, f"{base}/{spec.page}", spec)
        shots = [camera.shoot(time) for time in times]
        camera.close()
    tiles = f"scale=360:-2,tile={columns}x{math.ceil(len(times) / columns)}:padding=8"
    command = [*FFMPEG, "-f", "image2pipe", "-c:v", "mjpeg", "-i", "-", "-vf", tiles, "-frames:v", "1", str(out)]
    _run(command, b"".join(shots))
    return out
