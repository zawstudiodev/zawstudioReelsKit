from __future__ import annotations

from pathlib import Path

from reelskit.film.spec import FilmSpec, Scene, is_hex_color
from reelskit.project.margins import Element, violations
from reelskit.standards import FRAME_RATES, LAYOUT_SIZE, MAX_DURATION_S, MIN_DURATION_S


def _film_problems(spec: FilmSpec, root: Path) -> list[str]:
    problems: list[str] = []
    if spec.fps not in FRAME_RATES:
        problems.append(f"fps must be one of: {', '.join(map(str, FRAME_RATES))}")
    if spec.size != LAYOUT_SIZE:
        problems.append("size is the layout and must be 1080 x 1920, choose the output with --size")
    if not is_hex_color(spec.background):
        problems.append(f"invalid background color: {spec.background}")
    if not MIN_DURATION_S <= spec.duration_s <= MAX_DURATION_S:
        problems.append(f"film length must be from {MIN_DURATION_S} to {MAX_DURATION_S} seconds")
    for font in spec.fonts:
        if not (root / font).is_file():
            problems.append(f"missing font file: {font} (put it in work/assets/fonts)")
    if spec.logo is not None and not (root / spec.logo).is_file():
        problems.append(f"missing logo file: {spec.logo} (put it in work/assets/brand)")
    return problems


def _scene_problems(index: int, scene: Scene, spec: FilmSpec) -> list[str]:
    width, height = LAYOUT_SIZE
    problems: list[str] = []
    if scene.end > spec.duration_s:
        problems.append(f"scene {index} ends after the film ({scene.end:g} s > {spec.duration_s:g} s)")
    for box in scene.boxes:
        if box.x < 0 or box.y < 0 or box.x + box.w > width or box.y + box.h > height:
            problems.append(f"a box in scene {index} leaves the frame")
    if scene.logo is not None:
        if spec.logo is None:
            problems.append(f"scene {index} shows a logo, but the film has no logo file")
        if scene.logo.x < 0 or scene.logo.y < 0 or scene.logo.x + scene.logo.w > width:
            problems.append(f"the logo in scene {index} leaves the frame")
    return problems


def validate_film(spec: FilmSpec, root: Path) -> list[str]:
    """Return every rule the spec breaks. An empty list means it can be rendered."""
    problems = _film_problems(spec, root)
    elements: list[Element] = []
    for index, scene in enumerate(spec.scenes, start=1):
        problems += _scene_problems(index, scene, spec)
        width = scene.estimated_width()
        elements.append(Element(name=f"scene {index}", x=(LAYOUT_SIZE[0] - width) / 2, width=width))
    return problems + violations(elements)
