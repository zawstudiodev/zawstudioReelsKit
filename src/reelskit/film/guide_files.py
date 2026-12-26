"""Files next to ``film.json`` that tell the camera of a clip where to look."""

from __future__ import annotations

from collections.abc import Container
from dataclasses import dataclass
from pathlib import Path

from reelskit.film import screen_zoom, subject_path
from reelskit.film.screen_zoom import Recording, ZoomFile
from reelskit.film.subject_path import ReframeFile, Subject

ZOOM, FOLLOW = "zoom", "follow"
GUIDED_FITS = {ZOOM: screen_zoom.FILE_NAME, FOLLOW: subject_path.FILE_NAME}

type Guide = Recording | Subject


@dataclass(frozen=True, slots=True)
class GuideFiles:
    """Content of both files."""

    zoom: ZoomFile
    reframe: ReframeFile

    def guide(self, file: str, fit: str) -> Guide | None:
        """Return the entry of a clip in the file that belongs to its fit."""
        if fit == ZOOM:
            return self.zoom.recording(file)
        return self.reframe.subject(file) if fit == FOLLOW else None


def load(folder: Path, fits: Container[str]) -> GuideFiles:
    """Read the files that the fits of a film need. A missing file has no entries."""
    return GuideFiles(
        screen_zoom.load(folder / screen_zoom.FILE_NAME) if ZOOM in fits else ZoomFile(()),
        subject_path.load(folder / subject_path.FILE_NAME) if FOLLOW in fits else ReframeFile(()),
    )
