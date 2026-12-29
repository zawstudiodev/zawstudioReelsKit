"""Films made with Remotion, drawn by the Remotion CLI that the project has installed."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from reelskit import progress
from reelskit.delivery.output import replacing
from reelskit.delivery.profiles import Quality, Size
from reelskit.delivery.timing import Span
from reelskit.film import hyperframes
from reelskit.film.spec import FilmSpec
from reelskit.work_folder import work_folder

PROVIDER = "remotion"
SWITCH = "REELS_REMOTION"
ENTRY_SUFFIXES = (".js", ".jsx", ".ts", ".tsx")
LICENSE = "https://www.remotion.dev/docs/license"
CLI = Path("node_modules", "@remotion", "cli")
INSTALL = "run `npm install remotion @remotion/cli` in the folder of the composition"
_ID = re.compile(r"[A-Za-z0-9-]+")
DETAILS_LIMIT = 600


def enabled() -> bool:
    """The engine is off until the user says that the license of Remotion allows their use."""
    return os.environ.get(SWITCH) == "on"


def require_enabled() -> None:
    if not enabled():
        raise RuntimeError(
            f"Remotion is off: companies with more than 3 employees need a paid license, see {LICENSE}. "
            f"When yours allows the use, set {SWITCH}=on"
        )


def find_cli(entry: Path, root: Path) -> Path:
    """Return the script of the CLI in ``node_modules`` next to the entry file or above it. Nothing is downloaded."""
    for folder in entry.resolve().parents:
        package = folder / CLI / "package.json"
        if package.is_file():
            named = json.loads(package.read_text(encoding="utf-8")).get("bin")
            script = named.get("remotion") if isinstance(named, dict) else named
            if isinstance(script, str):
                return folder / CLI / script
        if folder == root.resolve():
            break
    raise RuntimeError(f"the Remotion CLI was not found for {entry.name}: {INSTALL}")


def _settings(spec: FilmSpec, root: Path) -> tuple[list[str], Path, str]:
    """Return the command that starts the CLI, the entry file and the composition id."""
    require_enabled()
    node = shutil.which("node")
    if node is None:
        raise RuntimeError("node was not found in PATH, install Node.js")
    if spec.composition is None or spec.remotion is None:
        raise RuntimeError("film.json needs composition and remotion for this provider")
    if not _ID.fullmatch(spec.remotion.id):
        raise RuntimeError("remotion: id may hold only letters, digits and hyphens")
    entry = (root / spec.composition).resolve()
    return [node, str(find_cli(entry, root))], entry, spec.remotion.id


def _run(command: list[str], folder: Path) -> None:
    environment = os.environ | {"NO_COLOR": "1", "DO_NOT_TRACK": "1"}
    result = subprocess.run(
        command,
        cwd=folder,
        env=environment,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        details = (result.stderr.strip() or result.stdout.strip())[-DETAILS_LIMIT:]
        raise RuntimeError(f"remotion failed: {details or f'exit code {result.returncode}'}")


def _props(spec: FilmSpec, folder: Path) -> str:
    assert spec.remotion is not None
    path = folder / "props.json"
    path.write_text(json.dumps(dict(spec.remotion.props)), encoding="utf-8")
    return f"--props={path}"


def _package(cli: str) -> Path:
    """Return the folder that holds ``node_modules``, where Remotion looks for its config."""
    path = Path(cli)
    return next(parent.parent for parent in path.parents if parent.name == "node_modules")


def build_render_command(
    start: list[str], entry: Path, composition: str, spec: FilmSpec, span: Span, out: Path, size: Size
) -> list[str]:
    command = [*start, "render", str(entry), composition, str(out), f"--frames={span.first}-{span.last - 1}"]
    command += [f"--scale={max(size.scale, 1):g}", "--codec=h264", f"--crf={hyperframes.INTERMEDIATE_CRF}"]
    return [*command, "--image-format=png", "--color-space=bt709", "--log=warn"]


def _require_shape(raw: Path, spec: FilmSpec, span: Span, size: Size) -> None:
    command = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-of", "json", "-show_entries"]
    command += ["stream=width,height,r_frame_rate,nb_frames", str(raw)]
    stream = json.loads(subprocess.run(command, capture_output=True, check=True).stdout)["streams"][0]
    top, bottom = (int(part) for part in stream["r_frame_rate"].split("/"))
    if abs(top / bottom - spec.fps) > 0.01:
        raise RuntimeError(f"the composition has {top / bottom:g} fps, set the same fps in film.json, not {spec.fps}")
    wanted = tuple(round(side * max(size.scale, 1)) for side in spec.size)
    if (stream["width"], stream["height"]) != wanted:
        drawn = f"{stream['width']} x {stream['height']}"
        raise RuntimeError(f"the composition draws {drawn}, but film.json needs {wanted[0]} x {wanted[1]}")
    if int(stream["nb_frames"]) < len(span.frames):
        raise RuntimeError(f"the composition ends before duration_s {spec.duration_s:g} of film.json")


def render(spec: FilmSpec, root: Path, out: Path, size: Size, quality: Quality, span: Span | None = None) -> Path:
    """Draw the film with Remotion, then encode it with the settings that all engines share."""
    start, entry, composition = _settings(spec, root)
    part = span or Span(0, round(spec.duration_s * spec.fps), spec.fps)
    with replacing(out) as target, work_folder("reels-remotion-") as folder:
        raw = folder / "raw.mp4"
        progress.start("frames", len(part.frames), later=None)
        command = build_render_command(start, entry, composition, spec, part, raw, size)
        _run([*command, _props(spec, folder)], _package(start[1]))
        _require_shape(raw, spec, part, size)
        hyperframes.encode(raw, target, spec, size, quality, part, whole=span is None)
    return out


def stills(spec: FilmSpec, root: Path, frames: list[int], folder: Path, size: Size | None = None) -> list[Path]:
    """Save chosen frames as PNG files. The composition is bundled once for all of them."""
    start, entry, composition = _settings(spec, root)
    package = _package(start[1])
    scale = max(size.scale, 1) if size else 1
    with work_folder("reels-remotion-") as temporary:
        bundle = temporary / "bundle"
        _run([*start, "bundle", str(entry), f"--out-dir={bundle}", "--log=warn"], package)
        props = _props(spec, temporary)
        pictures = [folder / f"{index:04d}.png" for index in range(len(frames))]
        for frame, picture in zip(frames, pictures, strict=True):
            command = [*start, "still", str(bundle), composition, str(picture.resolve()), f"--frame={frame}"]
            _run([*command, f"--scale={scale:g}", "--log=warn", props], package)
    return pictures


def still(spec: FilmSpec, root: Path, frame: Span, out: Path, size: Size) -> Path:
    """Save one frame as PNG of the wanted size."""
    with work_folder("reels-remotion-") as folder:
        picture = stills(spec, root, [frame.first], folder, size)[0]
        scale = f"scale={size.width}:{size.height}:flags=lanczos"
        command = ["ffmpeg", "-y", "-v", "error", "-i", str(picture), "-vf", scale, "-frames:v", "1", "-update", "1"]
        subprocess.run([*command, str(out)], check=True, capture_output=True)
    return out
