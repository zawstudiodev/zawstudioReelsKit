from __future__ import annotations

import shutil
from pathlib import Path
from typing import Protocol

from reelskit.delivery.profiles import Quality, Size
from reelskit.film import ffmpeg
from reelskit.film.spec import FilmSpec


class RenderProvider(Protocol):
    """Backend that turns a film spec into an MP4 file."""

    name: str

    def available(self) -> bool: ...

    def render(self, spec: FilmSpec, root: Path, out: Path, size: Size, quality: Quality) -> Path: ...


class FfmpegProvider:
    name = "ffmpeg"

    def available(self) -> bool:
        return shutil.which("ffmpeg") is not None

    def render(self, spec: FilmSpec, root: Path, out: Path, size: Size, quality: Quality) -> Path:
        return ffmpeg.render(spec, root, out, size, quality)


PROVIDERS: dict[str, RenderProvider] = {FfmpegProvider.name: FfmpegProvider()}


def get_provider(name: str) -> RenderProvider:
    if name not in PROVIDERS:
        raise ValueError(f"unknown provider '{name}'. Available: {', '.join(sorted(PROVIDERS))}")
    return PROVIDERS[name]
