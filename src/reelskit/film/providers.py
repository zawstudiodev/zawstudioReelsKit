from __future__ import annotations

import shutil
from pathlib import Path
from typing import Protocol, runtime_checkable

from reelskit import plugins
from reelskit.delivery.profiles import Quality, Size
from reelskit.delivery.timing import Span
from reelskit.film import ffmpeg, hyperframes
from reelskit.film.spec import FilmSpec


@runtime_checkable
class RenderProvider(Protocol):
    """Backend that turns a film spec into an MP4 file. ``setup`` says how to install its program."""

    name: str
    setup: str

    def available(self) -> bool: ...

    def render(
        self, spec: FilmSpec, root: Path, out: Path, size: Size, quality: Quality, span: Span | None = None
    ) -> Path: ...

    def still(self, spec: FilmSpec, root: Path, frame: Span, out: Path, size: Size) -> Path: ...

    def stills(self, spec: FilmSpec, root: Path, frames: list[int], folder: Path) -> list[Path]: ...


class FfmpegProvider:
    name = "ffmpeg"
    setup = "`reels doctor` shows the command that installs ffmpeg"

    def available(self) -> bool:
        return shutil.which("ffmpeg") is not None

    def render(
        self, spec: FilmSpec, root: Path, out: Path, size: Size, quality: Quality, span: Span | None = None
    ) -> Path:
        return ffmpeg.render(spec, root, out, size, quality, span)

    def still(self, spec: FilmSpec, root: Path, frame: Span, out: Path, size: Size) -> Path:
        return ffmpeg.still(spec, root, frame, out, size)

    def stills(self, spec: FilmSpec, root: Path, frames: list[int], folder: Path) -> list[Path]:
        return ffmpeg.stills(spec, root, frames, folder)


class HyperframesProvider:
    name = "hyperframes"
    setup = f"install Node.js 22.19 or newer, then run: {hyperframes.INSTALL}"

    def available(self) -> bool:
        return all(map(shutil.which, (hyperframes.PROGRAM, "ffmpeg", "ffprobe")))

    def render(
        self, spec: FilmSpec, root: Path, out: Path, size: Size, quality: Quality, span: Span | None = None
    ) -> Path:
        return hyperframes.render(spec, root, out, size, quality, span)

    def still(self, spec: FilmSpec, root: Path, frame: Span, out: Path, size: Size) -> Path:
        return hyperframes.still(spec, root, frame, out, size)

    def stills(self, spec: FilmSpec, root: Path, frames: list[int], folder: Path) -> list[Path]:
        return hyperframes.stills(spec, root, frames, folder)


PROVIDERS: dict[str, RenderProvider] = {
    provider.name: provider for provider in (FfmpegProvider(), HyperframesProvider())
}


def from_plugin(plugin: plugins.Plugin) -> RenderProvider:
    provider = plugin.load()
    if isinstance(provider, type) or not isinstance(provider, RenderProvider) or provider.name != plugin.name:
        raise plugin.error(f"it must be an object with the name '{plugin.name}' and every part of RenderProvider")
    return provider


def provider_names() -> list[str]:
    """Return the names that a film can use as its provider, also those of plugins that may not work."""
    return sorted({*PROVIDERS, *(plugin.name for plugin in plugins.installed("provider"))})


def get_provider(name: str) -> RenderProvider:
    """Return an engine of the kit or, when none has this name, the one of a plugin."""
    if name in PROVIDERS:
        return PROVIDERS[name]
    if plugin := plugins.find("provider", name):
        return from_plugin(plugin)
    raise ValueError(f"unknown provider '{name}'. Available: {', '.join(provider_names())}")


def require_provider(name: str) -> RenderProvider:
    """Return a provider whose programs are installed."""
    provider = get_provider(name)
    if not provider.available():
        raise RuntimeError(f"provider {provider.name} is not available on this computer: {provider.setup}")
    return provider
