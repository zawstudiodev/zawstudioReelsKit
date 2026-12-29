"""Mask videos that say which part of every picture stays: white stays, black is removed."""

from __future__ import annotations

import importlib
import re
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple

from reelskit.delivery.output import replacing
from reelskit.delivery.video_input import video_input
from reelskit.film.clips import read_source, video_colors
from reelskit.motion.render import packages_fix
from reelskit.standards import MATTE_CRF, MATTE_FPS, MATTE_KEY_BLEND, MATTE_KEY_SIMILARITY

_COLOR = re.compile(r"green|blue|#[0-9a-fA-F]{6}")

Masker = Callable[[bytes, int, int], bytes]


class Model(NamedTuple):
    """License of the repository that published the model, and whether it allows commercial use."""

    license: str
    commercial: bool
    origin: str


MODELS = {
    "u2net_human_seg": Model("Apache-2.0", True, "github.com/xuebinqin/U-2-Net"),
    "u2net": Model("Apache-2.0", True, "github.com/xuebinqin/U-2-Net"),
    "u2netp": Model("Apache-2.0", True, "github.com/xuebinqin/U-2-Net"),
    "isnet-general-use": Model("Apache-2.0", True, "github.com/xuebinqin/DIS"),
    "birefnet-portrait": Model("MIT", True, "github.com/ZhengPeng7/BiRefNet"),
    "bria-rmbg": Model("Bria model license, non-commercial", False, "huggingface.co/briaai"),
}


def usable_model(name: str) -> Model:
    """Return a model that may be used, or say why not."""
    model = MODELS.get(name)
    if model is None:
        known = ", ".join(key for key, value in MODELS.items() if value.commercial)
        raise ValueError(f"the license of the model {name} is not known, use one of: {known}")
    if not model.commercial:
        raise ValueError(f"the model {name} is refused: {model.license}")
    return model


def rembg_masker(name: str) -> Masker:
    """Return the masks of a model of the package rembg, which downloads the model on its first use."""
    usable_model(name)
    try:
        rembg: Any = importlib.import_module("rembg")
        numpy: Any = importlib.import_module("numpy")
    except ImportError:
        raise RuntimeError(f"missing package: rembg. Run: {packages_fix('matte')}") from None
    session = rembg.new_session(name)

    def mask(pixels: bytes, width: int, height: int) -> bytes:
        picture = numpy.frombuffer(pixels, numpy.uint8).reshape(height, width, 3)
        return bytes(numpy.ascontiguousarray(rembg.remove(picture, session=session, only_mask=True)).tobytes())

    return mask


def matte_file(clip: Path) -> Path:
    return clip.with_name(f"{clip.stem}.matte.mp4")


def _encoded(out: Path) -> list[str]:
    return ["-c:v", "libx264", "-preset", "medium", "-crf", str(MATTE_CRF), "-pix_fmt", "gray", str(out)]


def key_matte(clip: Path, color: str, out: Path) -> None:
    """Make the mask of a screen of one color with ffmpeg alone."""
    if not _COLOR.fullmatch(color):
        raise ValueError(f"the key color must be green, blue or such as #00ff00, not {color!r}")
    value = {"green": "0x00ff00", "blue": "0x0000ff"}.get(color, color.replace("#", "0x"))
    key = f"chromakey={value}:{MATTE_KEY_SIMILARITY}:{MATTE_KEY_BLEND}"
    filters = ",".join([*video_colors(read_source(clip)), key, "format=yuva420p", "alphaextract", "format=gray"])
    command = ["ffmpeg", "-y", "-v", "error", *video_input(clip), "-map", "0:V:0", "-vf", filters]
    with replacing(out) as target:
        result = subprocess.run(
            [*command, "-fps_mode", "passthrough", *_encoded(target)],
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(f"ffmpeg failed: {result.stderr[-400:]}")


def model_matte(clip: Path, masker: Masker, out: Path) -> None:
    """Make the mask of every picture with a model."""
    source = read_source(clip)
    width, height = source.upright_size
    rate = f"{source.rate or MATTE_FPS:.6f}"
    filters = ",".join([f"fps={rate}", *video_colors(source), "format=rgb24"])
    read = ["ffmpeg", "-v", "error", *video_input(clip), "-map", "0:V:0", "-vf", filters, "-f", "rawvideo", "-"]
    write = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{width}x{height}"]
    write += ["-framerate", rate, "-i", "-"]
    with replacing(out) as target:
        with (
            subprocess.Popen(read, stdout=subprocess.PIPE) as reader,
            subprocess.Popen([*write, *_encoded(target)], stdin=subprocess.PIPE) as writer,
        ):
            assert reader.stdout is not None and writer.stdin is not None
            while len(pixels := reader.stdout.read(width * height * 3)) == width * height * 3:
                writer.stdin.write(masker(pixels, width, height))
            writer.stdin.close()
        if reader.returncode or writer.returncode:
            raise RuntimeError(f"ffmpeg cannot make the mask of {clip.name}")
