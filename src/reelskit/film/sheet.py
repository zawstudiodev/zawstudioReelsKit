from __future__ import annotations

import shutil
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path

from reelskit.delivery.profiles import Zones
from reelskit.delivery.sheet import sheet_filter
from reelskit.delivery.timing import first_frame
from reelskit.film import animation
from reelskit.film.providers import require_provider
from reelskit.film.scene import Scene
from reelskit.film.spec import FilmSpec
from reelskit.work_folder import work_folder


def _scene_frames(scene: Scene, fps: int, total: int) -> tuple[int, ...]:
    """Return the first frame with every text, the middle and the last frame, or nothing for a scene without one."""
    frames = scene.frames(fps)
    first, last = frames.start, min(frames.stop, total) - 1
    if last < first:
        return ()
    shown = max((block.start + animation.enter_length(block) for block in scene.blocks), default=scene.start)
    if scene.transition is not None:
        shown = max(shown, scene.start + scene.transition.length)
    whole = min(first_frame(shown, fps), last)
    return whole, max(whole, (first + last) // 2), last


def _spread(frames: Sequence[int], limit: int) -> list[int]:
    """Choose at most ``limit`` frames at even distances."""
    count = min(limit, len(frames))
    return [frames[(2 * index + 1) * len(frames) // (2 * count)] for index in range(count)]


def review_frames(spec: FilmSpec, limit: int) -> list[int]:
    """Choose at most ``limit`` frames for a sheet: every scene after its fade, in the middle and at its end.

    Many scenes get two frames each, then one, and then some scenes are left out at even distances.
    A composition names no scenes, so its frames are spread over the whole film.
    """
    total = round(spec.duration_s * spec.fps)
    scenes = [frames for scene in spec.scenes if (frames := _scene_frames(scene, spec.fps, total))]
    if not scenes:
        return _spread(range(total), limit)
    for step in (slice(None), slice(None, None, 2), slice(1, 2)):
        chosen = sorted({frame for frames in scenes for frame in frames[step]})
        if len(chosen) <= limit:
            return chosen
    return _spread(chosen, limit)


def _tile(pictures: bytes, count: int, out: Path, zones: Zones | None) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    command = ["ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-c:v", "png", "-i", "-"]
    command += ["-vf", sheet_filter(count, zones), "-frames:v", "1", "-update", "1", str(out)]
    result = subprocess.run(command, input=pictures, capture_output=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {result.stderr.decode('utf-8', 'replace').strip()[-600:]}")


def save_frames(spec: FilmSpec, root: Path, files: Mapping[int, Path]) -> None:
    """Draw each frame with the engine of the film and save it to its file as PNG."""
    provider = require_provider(spec.provider)
    frames = sorted(files)
    with work_folder("reels-sheet-") as temporary:
        folder = temporary / "frames"
        folder.mkdir()
        drawn = provider.stills(spec, root, frames, folder, light=True)
        if len(drawn) != len(frames):
            raise RuntimeError(f"{provider.name} drew {len(drawn)} of {len(frames)} frames")
        for frame, picture in zip(frames, drawn, strict=True):
            shutil.copyfile(picture, files[frame])


def contact_sheet(spec: FilmSpec, root: Path, frames: list[int], out: Path, zones: Zones | None = None) -> Path:
    """Draw chosen frames with the engine of the film and tile them in this order, with ``zones`` shaded."""
    provider = require_provider(spec.provider)
    unique = sorted(set(frames))
    with work_folder("reels-sheet-") as temporary:
        folder = temporary / "frames"
        folder.mkdir()
        files = provider.stills(spec, root, unique, folder, light=True)
        if len(files) != len(unique):
            raise RuntimeError(f"{provider.name} drew {len(files)} of {len(unique)} frames")
        pictures = {frame: file.read_bytes() for frame, file in zip(unique, files, strict=True)}
    _tile(b"".join(pictures[frame] for frame in frames), len(frames), out, zones)
    return out
