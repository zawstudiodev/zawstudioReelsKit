"""What ``reels zoom`` and ``reels reframe`` have in common: both make the points of clips with one fit."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from pathlib import Path

from reelskit.cli.checks import require_engine_file
from reelskit.film.guide_files import Guide
from reelskit.film.spec import load_spec
from reelskit.project import guided_clips
from reelskit.project.guided_clips import Use


def find(project_dir: Path, fit: str) -> dict[str, list[Use]]:
    path = require_engine_file(project_dir)
    if path.name != "film.json":
        raise ValueError(f"{path.name} has no clips with the fit {fit}, only a scene of film.json can have one")
    clips = guided_clips.uses(load_spec(path), fit)
    if not clips:
        raise ValueError(f'no clip in {path} has the fit {fit}, write "fit": "{fit}" next to the file of the clip')
    return clips


def choose(clips: Iterable[str], clip: Path | None, fit: str) -> list[str]:
    """Return the clip that the author named, or all of them."""
    if clip is None:
        return list(clips)
    files = [file for file in clips if Path(file) == clip]
    if not files:
        raise ValueError(f"no clip {clip} with the fit {fit}, use one of: {', '.join(clips)}")
    return files


def require_free(path: Path, saved: Iterable[Guide], files: Sequence[str]) -> None:
    """Protect the points that a person has corrected."""
    taken = {Path(entry.file) for entry in saved}
    if kept := [file for file in files if Path(file) in taken]:
        raise FileExistsError(
            f"{path} already has points for {', '.join(kept)}. Add --replace to make new ones, or name another clip "
            "with --clip"
        )


def count(entries: Iterable[Guide]) -> str:
    points = sum(len(entry.points) for entry in entries)
    return "1 point" if points == 1 else f"{points} points"
