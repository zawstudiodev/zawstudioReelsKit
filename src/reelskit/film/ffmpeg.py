from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from reelskit.delivery.encoding import video_arguments
from reelskit.delivery.profiles import QUALITIES, SIZES, Quality, Size
from reelskit.film.spec import FilmSpec

LINE_SPACING = 1.2
LOGO_FILE = "logo.png"


def _color(value: str) -> str:
    return "0x" + value.removeprefix("#")


def _line_file(scene_index: int, line_index: int) -> str:
    return f"scene{scene_index}_line{line_index}.txt"


def _logo_sources(spec: FilmSpec) -> list[str]:
    logos = [(index, scene.logo) for index, scene in enumerate(spec.scenes) if scene.logo is not None]
    if not logos:
        return []
    if spec.logo is None:
        raise ValueError("scenes use a logo, but the film has no logo file")
    outputs = "".join(f"[src{index}]" for index in range(len(logos)))
    scaled = [f"[src{k}]scale={logo.w}:-1,format=rgba[lg{index}]" for k, (index, logo) in enumerate(logos)]
    return [f"[0:v]split={len(logos)}{outputs}", *scaled]


def _scene_layers(spec: FilmSpec) -> list[str]:
    """Return the drawing filters in paint order, without their input and output labels."""
    layers: list[str] = []
    for index, scene in enumerate(spec.scenes):
        alpha = f"clip((t-{scene.start:g})/{max(scene.fade_s, 0.01):g}\\,0\\,1)"
        enable = f"between(t\\,{scene.start:g}\\,{scene.end:g})"
        for box in scene.boxes:
            layers.append(
                f"drawbox=x={box.x}:y={box.y}:w={box.w}:h={box.h}:color={_color(box.color)}:t=fill:enable={enable}"
            )
        if scene.logo is not None:
            layers.append(f"[lg{index}]overlay=x={scene.logo.x}:y={scene.logo.y}:enable={enable}")
        for line_index in range(len(scene.lines)):
            y = scene.y + round(line_index * scene.size * LINE_SPACING)
            layers.append(
                f"drawtext=fontfile={spec.fonts[scene.font or spec.font]}:textfile={_line_file(index, line_index)}"
                f":fontsize={scene.size}:fontcolor={_color(scene.color)}"
                f":x=(w-text_w)/2:y={y}:alpha={alpha}:enable={enable}"
            )
    return layers


def _soundtrack(spec: FilmSpec) -> list[str]:
    return [
        f"sine=frequency=110:duration={spec.duration_s:g}[s1]",
        f"sine=frequency=165:duration={spec.duration_s:g}[s2]",
        "[s1][s2]amix=inputs=2:normalize=0,volume=0.3,afade=t=in:d=1,"
        f"afade=t=out:st={max(spec.duration_s - 1, 0):g}:d=1,"
        f"loudnorm=I={spec.audio_lufs:g}:TP=-1.5:LRA=11[aout]",
    ]


def build_filter_graph(spec: FilmSpec) -> str:
    width, height = spec.size
    canvas = f"color=c={_color(spec.background)}:s={width}x{height}:r={spec.fps}:d={spec.duration_s:g}[v0]"
    layers = _scene_layers(spec)
    chain = [f"[v{index}]{layer}[v{index + 1}]" for index, layer in enumerate(layers)]
    output = f"[v{len(layers)}]format=yuv420p[vout]"
    return ";".join([canvas, *_logo_sources(spec), *chain, output, *_soundtrack(spec)])


def build_command(
    spec: FilmSpec, out: Path, size: Size = SIZES["1080p"], quality: Quality = QUALITIES["standard"]
) -> list[str]:
    spec = spec.scaled(size.scale)
    command = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    if spec.logo is not None:
        command += ["-framerate", str(spec.fps), "-loop", "1", "-i", LOGO_FILE]
    command += ["-filter_complex", build_filter_graph(spec), "-map", "[vout]", "-map", "[aout]"]
    command += video_arguments(spec.fps, size, quality)
    command += [
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-t",
        f"{spec.duration_s:g}",
        "-movflags",
        "+faststart",
        str(out),
    ]
    return command


def _collect_inputs(spec: FilmSpec, root: Path, folder: Path) -> None:
    """Copy inputs under plain names, because ffmpeg filters cannot take Windows drive paths."""
    for source, name in spec.fonts.items():
        shutil.copyfile(root / source, folder / name)
    if spec.logo is not None:
        shutil.copyfile(root / spec.logo, folder / LOGO_FILE)
    for scene_index, scene in enumerate(spec.scenes):
        for line_index, line in enumerate(scene.lines):
            (folder / _line_file(scene_index, line_index)).write_text(line, encoding="utf-8")


def render(spec: FilmSpec, root: Path, out: Path, size: Size, quality: Quality) -> Path:
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg was not found in PATH")
    out = out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="reels-render-") as temporary:
        folder = Path(temporary)
        _collect_inputs(spec, root, folder)
        result = subprocess.run(
            build_command(spec, out, size, quality),
            cwd=folder,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {result.stderr[-600:]}")
    return out
