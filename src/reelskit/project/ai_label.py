"""Reminds of the "made with AI" label when a film uses material that an AI tool made or changed."""

from __future__ import annotations

from collections.abc import Mapping
from contextlib import suppress
from pathlib import Path

from reelskit.project import origin
from reelskit.project.assets import find_record
from reelskit.project.used_assets import used_assets
from reelskit.schema import SpecError, read_object

ORIGINS = ("recorded", "drawn", "ai-generated", "ai-edited")
AI_ORIGINS = ("ai-generated", "ai-edited")
DECISIONS = ("in-film", "in-post", "not-needed")
POST_TEXTS = {
    "en": "Contains material made or changed with AI.",
    "pl": "Zawiera materiały wygenerowane lub zmienione przez AI.",
}


def is_ai(extra: Mapping[str, object]) -> bool:
    """A noted origin decides. Without one, a noted AI tool, model, prompt or seed counts."""
    noted = extra.get("origin")
    return noted in AI_ORIGINS if noted in ORIGINS else bool(origin.made_by_ai(extra))


def materials(film: Path, root: Path) -> list[Path]:
    """Return the files of the film that an AI tool made or changed, by the notes in their manifests."""
    found: list[Path] = []
    for file in used_assets(film, root).files:
        entry = find_record(root, file)
        if entry and is_ai(entry[1].extra):
            found.append(file)
    return found


def field_problems(config: Mapping[str, object]) -> list[str]:
    decision = config.get("ai_label")
    if decision is None or decision in DECISIONS:
        return []
    return [f"ai_label must be one of {', '.join(DECISIONS)}"]


def post_text(language: object) -> str:
    return POST_TEXTS.get(str(language or "").lower()[:2], POST_TEXTS["en"])


def notes(project_dir: Path, root: Path) -> list[str]:
    """Ask for a decision while there is none, and for the label of a film that should carry it."""
    data = project_dir / "data"
    film = next((data / name for name in ("motion.json", "film.json") if (data / name).is_file()), None)
    if film is None:
        return []
    with suppress(OSError, ValueError, SpecError):
        config = read_object(data / "reel.json")
        decision = config.get("ai_label")
        if decision == "in-film" and film.name == "film.json" and not read_object(film).get("ai_label"):
            return ['reel.json says that the AI label is in the film, but film.json has no "ai_label"']
        if decision in DECISIONS or not (found := materials(film, root)):
            return []
        names = ", ".join(file.as_posix() for file in found)
        return [
            f"the film uses AI material ({names}). If it looks or sounds real, label it, for example: "
            f'"{post_text(config.get("language"))}". Save your decision in reel.json as "ai_label": '
            f'"in-film", "in-post" or "not-needed"'
        ]
    return []
