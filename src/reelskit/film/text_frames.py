"""Draws moments of a text film together with the place, the size and the colors of their texts."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from reelskit.delivery.text_frame import DARK, LIGHT, ShownText, TextFrame
from reelskit.film.captions import CaptionScene, caption_blocks
from reelskit.film.font import Font, readable_font
from reelskit.film.layout import line_widths
from reelskit.film.providers import require_provider
from reelskit.film.spec import FilmSpec, Scene
from reelskit.standards import BOLD_WEIGHT, VISIBLE_OPACITY


def _is_visible(block: Scene, frame: int, fps: int) -> bool:
    if frame not in block.frames(fps):
        return False
    is_faded = not isinstance(block, CaptionScene) and block.fade_s * fps > 1
    return not is_faded or (frame / fps - block.start) / block.fade_s >= VISIBLE_OPACITY


def _shown_text(name: str, block: Scene, font: Font | None) -> ShownText:
    areas = block.areas(line_widths(block, font))
    return ShownText(
        text=block.text,
        left=min(area.left for area in areas),
        top=min(area.top for area in areas),
        right=max(area.left + area.width for area in areas),
        bottom=max(area.top + area.height for area in areas),
        size=block.size,
        bold=font is not None and font.weight >= BOLD_WEIGHT,
        name=name,
    )


def shown_texts(spec: FilmSpec, root: Path, frames: Sequence[int]) -> list[tuple[ShownText, ...]]:
    """Return the texts that each frame shows, also its caption. A composition does not name its texts."""
    if spec.composition is not None:
        return [()] * len(frames)
    blocks: dict[str, Scene] = {**spec.blocks, **caption_blocks(spec, root)}
    fonts = {file: readable_font(root / file) for file in {block.font or spec.font for block in blocks.values()}}
    texts = {name: _shown_text(name, block, fonts[block.font or spec.font]) for name, block in blocks.items()}
    return [
        tuple(texts[name] for name, block in blocks.items() if _is_visible(block, frame, spec.fps)) for frame in frames
    ]


def _with_letters(spec: FilmSpec, color: str) -> FilmSpec:
    """Return the film with all its texts in one color."""
    scenes = tuple(
        replace(scene, texts=tuple(replace(text, color=color) for text in scene.texts))
        if scene.texts
        else replace(scene, color=color)
        for scene in spec.scenes
    )
    return replace(spec, scenes=scenes, captions=spec.captions and replace(spec.captions, color=color))


def text_frames(spec: FilmSpec, root: Path, frames: Sequence[int], folder: Path) -> list[TextFrame]:
    """Draw frames of the film in the size of its layout. The same frame can be wanted twice."""
    provider = require_provider(spec.provider)
    chosen, texts = sorted(set(frames)), shown_texts(spec, root, frames)

    def draw(version: FilmSpec, name: str) -> dict[int, Path]:
        (folder / name).mkdir(parents=True)
        return dict(zip(chosen, provider.stills(version, root, chosen, folder / name), strict=True))

    pictures = draw(spec, "picture")
    dark, light = (draw(_with_letters(spec, color), color[1:]) if any(texts) else pictures for color in (DARK, LIGHT))
    return [
        TextFrame(pictures[frame], dark[frame], light[frame], *spec.size, shown)
        for frame, shown in zip(frames, texts, strict=True)
    ]
