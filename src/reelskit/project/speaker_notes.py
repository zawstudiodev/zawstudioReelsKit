"""What a person should look at in the colors of the speakers, in the place where the film of a project shows them."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from reelskit.delivery.settings import engine_file, read_json
from reelskit.film.spec import is_hex_color
from reelskit.project import theme
from reelskit.project.speakers import OUTLINE_COLOR, TEXT_COLOR, Speaker, color_problems

TEXT_FILM = "film.json"


def _is_color(value: Any) -> bool:
    return isinstance(value, str) and is_hex_color(value)


def _behind(film: Mapping[str, Any], style: Mapping[str, Any]) -> tuple[str, str] | None:
    """Return the color behind the captions of a text film and its name, or None when a clip or a box can be there."""
    if style.get("box_color"):
        return style["box_color"], "box_color"
    scenes = film.get("scenes")
    texts = [scene for scene in scenes if isinstance(scene, dict)] if isinstance(scenes, list) else []
    covered = not texts or any(scene.get("clip") or scene.get("boxes") for scene in texts)
    return None if covered else (film.get("background", ""), "background")


def _text_film_notes(path: Path, speakers: Mapping[str, Speaker]) -> list[str]:
    film = theme.apply(read_json(path), Path.cwd())
    style = film.get("captions")
    style = style if isinstance(style, dict) else {}
    behind = _behind(film, style)
    color = style.get("color", TEXT_COLOR)
    readable = behind if behind and _is_color(behind[0]) else None
    return color_problems(speakers, color if _is_color(color) else TEXT_COLOR, readable)


def speaker_notes(project_dir: Path, speakers: Mapping[str, Speaker]) -> list[str]:
    """Return colors that a viewer cannot tell apart or read. A wrong color of the film has its own message."""
    path = engine_file(project_dir)
    if path is not None and path.name == TEXT_FILM:
        return _text_film_notes(path, speakers) if speakers else []
    return color_problems(speakers, TEXT_COLOR, (OUTLINE_COLOR, "the outline of the caption styles"))
