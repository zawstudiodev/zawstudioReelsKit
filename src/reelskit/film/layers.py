"""Layers of a text film in files of their own: the picture behind the texts, and the texts on a transparent picture."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from reelskit import progress
from reelskit.delivery.encoding import video_arguments, video_filter
from reelskit.delivery.profiles import Quality, Size
from reelskit.delivery.timing import Span
from reelskit.film import clips
from reelskit.film.captions import with_captions
from reelskit.film.ffmpeg import picture_graph, run, start_command
from reelskit.film.spec import FilmSpec, Scene
from reelskit.motion.overlay import Overlay, target_arguments

BLACK, WHITE = "#000000", "#FFFFFF"
FILES_AT_ONCE = 8
DIVIDED = "if(y\\,min(255\\,x*255/y)\\,0)"
_LABEL = re.compile(r"\[([a-z]+\d*)\]")


def _without_texts(spec: FilmSpec) -> FilmSpec:
    """Keep the background and the clips."""
    scenes = tuple(replace(scene, text="", texts=(), boxes=(), logo=None) for scene in spec.scenes if scene.clip)
    return replace(spec, scenes=scenes, logo=None, captions=None)


def _parts(spans: Sequence[Span]) -> str:
    """Return the filters that give every span of the drawn film to an output of its own."""
    outputs = "".join(f"[part{index}]" for index, _ in enumerate(spans))
    cuts = (
        f"[part{index}]trim=start_frame={span.first}:end_frame={span.last},setpts=PTS-STARTPTS[out{index}]"
        for index, span in enumerate(spans)
    )
    return ";".join([f"[vout]split={len(spans)}{outputs}", *cuts])


def save_pictures(
    spec: FilmSpec, root: Path, spans: Sequence[Span], files: Sequence[Path], size: Size, quality: Quality
) -> None:
    """Save the film without its texts and sound, one file for each span. One pass draws the film for several files."""
    spec = _without_texts(spec)
    parts = clips.read_parts(spec, root)
    scaled = spec.scaled(size.scale)
    finish = f"{video_filter(*scaled.size)},{progress.FRAME_FILTER}"
    picture = ";".join(picture_graph(scaled, finish, parts))
    for first in range(0, len(spans), FILES_AT_ONCE):
        chosen = spans[first : first + FILES_AT_ONCE]
        command = [*start_command(scaled, parts), "-filter_complex", f"{picture};{_parts(chosen)}"]
        for index, file in enumerate(files[first : first + FILES_AT_ONCE]):
            command += ["-map", f"[out{index}]", *video_arguments(spec.fps, size, quality)]
            command += ["-movflags", "+faststart", str(file)]
        progress.start("scenes", chosen[-1].last)
        run(spec, root, command, files[first])


def _drawn_on(spec: FilmSpec, background: str, mark: str) -> str:
    """Return the drawing of a film on one color. The mark keeps its labels apart from those of another drawing."""
    drawing = ";".join(picture_graph(replace(spec, background=background), "format=gbrp", ()))
    return _LABEL.sub(rf"[{mark}\1]", drawing)


def _transparent_graph(spec: FilmSpec, overlay: Overlay) -> str:
    """Draw the film on black and on white. The difference of both gives the transparency of every point.

    It works for each drawing filter, while some of them cannot draw on a transparent picture. The colors are divided
    by the transparency with a table, because ``unpremultiply`` of ffmpeg 9 leaves colors as they are when nothing marks
    them as multiplied, and older versions do not know such a mark.
    """
    return ";".join(
        [
            _drawn_on(spec, BLACK, "black"),
            _drawn_on(spec, WHITE, "white"),
            "[blackvout]split[color][dark]",
            "[dark][whitevout]blend=all_mode=difference,negate,split[opacity][mask]",
            f"[color][opacity]lut2=c0={DIVIDED}:c1={DIVIDED}:c2={DIVIDED}[divided]",
            "[mask]extractplanes=g[alpha]",
            f"[divided][alpha]alphamerge,{overlay.filters},{progress.FRAME_FILTER}[vout]",
        ]
    )


def save_texts(spec: FilmSpec, root: Path, file: Path, size: Size, quality: Quality, overlay: Overlay) -> None:
    """Save the texts, boxes and logos of a film on a transparent picture."""
    scaled = spec.scaled(size.scale)
    span = Span(0, round(spec.duration_s * spec.fps), spec.fps)
    command = [*start_command(scaled, ()), "-filter_complex", _transparent_graph(scaled, overlay), "-map", "[vout]"]
    progress.start("titles", len(span.frames))
    run(scaled, root, [*command, "-t", f"{span.duration:.6f}", *target_arguments(overlay, quality, span, file)], file)


def _moved(scene: Scene, seconds: float) -> Scene:
    texts = tuple(
        block if block.start is None else replace(block, start=max(block.start - seconds, 0)) for block in scene.texts
    )
    return replace(scene, start=max(scene.start - seconds, 0), end=scene.end - seconds, texts=texts)


def title_film(spec: FilmSpec, scene: Scene) -> tuple[FilmSpec, int]:
    """Return a film with only the texts of one scene, and the frame of the whole film at which it starts."""
    first = scene.frames(spec.fps).start
    offset = first if first / spec.fps <= scene.start else first - 1
    moved = _moved(scene, offset / spec.fps)
    logo = spec.logo if scene.logo else None
    length = moved.frames(spec.fps).stop / spec.fps
    return replace(spec, scenes=(moved,), duration_s=length, logo=logo, captions=None), offset


def has_texts(scene: Scene) -> bool:
    return bool(scene.blocks or scene.boxes or scene.logo)


def caption_film(spec: FilmSpec, root: Path) -> FilmSpec:
    """Return a film with only the captions."""
    return with_captions(replace(spec, scenes=(), logo=None), root)
