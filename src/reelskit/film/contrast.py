"""Measures the contrast of every text and caption in a text film."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path

from reelskit import progress
from reelskit.delivery.contrast import (
    BLACK,
    BOLD_WEIGHT,
    WHITE,
    Box,
    Picture,
    Reading,
    Text,
    measure,
    needed_contrast,
    title,
)
from reelskit.delivery.timing import first_frame
from reelskit.film.captions import CaptionScene, with_captions
from reelskit.film.ffmpeg import raw_stills
from reelskit.film.font import readable_font
from reelskit.film.layout import line_widths
from reelskit.film.spec import FilmSpec, Scene
from reelskit.standards import CONTRAST_STEP_S


@dataclass(frozen=True, slots=True, eq=False)
class _Shown:
    """Text with its place in the picture and the frames that show it. Two equal texts stay two texts."""

    name: str
    block: Scene
    box: Box
    bold: bool
    frames: range

    @property
    def words(self) -> str:
        return " ".join(self.block.text.split())

    def measured(self, readings: list[Reading]) -> Text:
        field = "box_color" if isinstance(self.block, CaptionScene) else "boxes"
        needed = needed_contrast(self.block.size, bold=self.bold)
        return Text(self.name, self.words, needed, f"box behind it with `{field}`", tuple(readings))


def _painted(spec: FilmSpec, color: str) -> FilmSpec:
    """Return the film with all letters in one color. Boxes, also those of captions, keep theirs."""
    scenes = (
        replace(scene, texts=tuple(replace(block, color=color) for block in scene.texts))
        if scene.texts
        else replace(scene, color=color)
        for scene in spec.scenes
    )
    return replace(spec, scenes=tuple(scenes))


def _shown_texts(spec: FilmSpec, root: Path, own_scenes: int) -> list[_Shown]:
    """Find the place of every text. The captions are the scenes after the own ones of the film."""
    fonts = {file: readable_font(root / file) for file in spec.fonts}
    total = round(spec.duration_s * spec.fps)
    found: list[_Shown] = []
    for number, scene in enumerate(spec.scenes, start=1):
        name = f"scene {number}" if number <= own_scenes else f"caption {number - own_scenes}"
        for block in scene.blocks:
            font = fonts[block.font or spec.font]
            areas = block.areas(line_widths(block, font))
            left, right = min(area.left for area in areas), max(area.left + area.width for area in areas)
            box = left, block.top, right, block.top + block.height
            frames = block.frames(spec.fps)
            bold = font is not None and font.weight >= BOLD_WEIGHT
            found.append(_Shown(name, block, box, bold, range(frames.start, min(frames.stop, total))))
    return found


def _moments(texts: list[_Shown], fps: int) -> list[int]:
    """Return the frames to draw: a steady grid as long as there is a text, and the middle of the shortest texts."""
    chosen: set[int] = set()
    for text in texts:
        steps = range(int(text.frames.start / fps / CONTRAST_STEP_S), int(text.frames.stop / fps / CONTRAST_STEP_S) + 1)
        grid = {first_frame(step * CONTRAST_STEP_S, fps) for step in steps} & set(text.frames)
        chosen |= grid or set(text.frames[len(text.frames) // 2 :][:1])
    return sorted(chosen)


def _readings(spec: FilmSpec, root: Path, texts: list[_Shown]) -> Iterator[tuple[_Shown, Reading]]:
    """Draw the film with its own, with white and with black letters at the same time, and measure what it shows."""
    frames = _moments(texts, spec.fps)
    if not frames:
        return
    progress.start("contrast", len(frames))
    with (
        raw_stills(spec, root, frames) as film,
        raw_stills(_painted(spec, WHITE), root, frames) as white,
        raw_stills(_painted(spec, BLACK), root, frames) as black,
    ):
        for frame, *pixels in zip(frames, film, white, black, strict=True):
            picture, time = Picture(spec.size[0], *pixels), round(frame / spec.fps, 3)
            for text in texts:
                if frame in text.frames and (reading := measure(picture, text.box, text.block.size, time)):
                    yield text, reading
            progress.advance()


def measure_texts(spec: FilmSpec, root: Path) -> tuple[list[Text], list[str]]:
    """Measure every text of the film and its captions. The second list names the texts that nobody can see."""
    own_scenes = len(spec.scenes)
    spec = with_captions(spec, root)
    found: dict[_Shown, list[Reading]] = {text: [] for text in _shown_texts(spec, root, own_scenes)}
    for text, reading in _readings(spec, root, list(found)):
        found[text].append(reading)
    measured = [text.measured(readings) for text, readings in found.items() if readings]
    return measured, [title(text.name, text.words) for text, readings in found.items() if not readings]
