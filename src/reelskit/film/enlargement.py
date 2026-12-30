"""Sources of a text film that have fewer pixels than the output needs."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path

from reelskit.delivery.profiles import Size
from reelskit.film.clips import read_source
from reelskit.film.picture import picture_size
from reelskit.film.spec import FilmSpec


def _factors(spec: FilmSpec, root: Path, size: Size) -> Iterator[tuple[str, float]]:
    """Return each use of a source with the factor by which the render scales it."""
    scale = size.width / spec.size[0]
    width, height = spec.size
    reads_video = shutil.which("ffprobe") is not None
    for look in spec.backgrounds.values():
        if look.picture is not None and (image := picture_size(root / look.picture)):
            yield look.picture, scale * max(width / image[0], height / image[1])
    for scene in spec.scenes:
        if scene.logo is not None and spec.logo is not None and (logo := picture_size(root / spec.logo)):
            yield spec.logo, scene.logo.w * scale / logo[0]
        for placed in scene.images:
            if image := picture_size(root / placed.file):
                yield placed.file, placed.w * scale / image[0]
        if (clip := scene.clip) is None:
            continue
        if clip.fill_image is not None and (image := picture_size(root / clip.fill_image)):
            yield clip.fill_image, scale * max(width / image[0], height / image[1])
        if reads_video:
            video = clip.crop[2:] if clip.crop else read_source(root / clip.file).upright_size
            fit = min if clip.fit == "contain" else max
            yield clip.file, scale * fit(width / video[0], (height - (clip.y or 0)) / video[1])


def enlargement_notes(spec: FilmSpec, root: Path, size: Size) -> list[str]:
    """Name each source that the render enlarges at this size, with its largest factor."""
    largest: dict[str, float] = {}
    for file, factor in _factors(spec, root, size):
        largest[file] = max(factor, largest.get(file, 0))
    return [
        f"{file} is enlarged {factor:.1f} times at {size.name} and looks soft, use a larger file"
        for file, factor in largest.items()
        if round(factor, 1) > 1
    ]
