"""Finds a sentence in the captions of every project."""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from pathlib import Path

from reelskit.project import captions
from reelskit.project.overview import is_project
from reelskit.project.scaffold import run_folder
from reelskit.schema import read_object


@dataclass(frozen=True, slots=True)
class Match:
    project: str
    folder: str
    start: float
    end: float
    text: str


@dataclass(frozen=True, slots=True)
class Found:
    """``unreadable`` holds the projects whose captions cannot be read, with the reason."""

    matches: tuple[Match, ...]
    projects: int
    unreadable: tuple[tuple[str, str], ...]


def _plain(text: str) -> str:
    """Make texts equal that look the same: without regard to case, line breaks and the way letters are saved."""
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def caption_file(project: Path) -> Path:
    """Return the file that ``film.json`` names, or the usual captions of the project."""
    film = project / "data" / "film.json"
    if film.is_file():
        match read_object(film):
            case {"captions": {"file": str(name)}}:
                return run_folder(project) / name
    return project / "data" / captions.FILE_NAME


def search(home: Path, text: str) -> Found:
    """Search the projects in a folder, in the order of their names. A project without captions has no match."""
    wanted = _plain(text)
    if not wanted:
        raise ValueError("give a text to search for")
    folders = [folder for folder in home.iterdir() if is_project(folder)] if home.is_dir() else []
    matches: list[Match] = []
    unreadable: list[tuple[str, str]] = []
    for folder in sorted(folders, key=lambda folder: (folder.name.casefold(), folder.name)):
        try:
            file = caption_file(folder)
            found = list(map(captions.unmarked, captions.load(file))) if file.is_file() else []
        except (OSError, ValueError, RecursionError) as error:
            unreadable.append((folder.name, str(error)))
            continue
        matches += [
            Match(folder.name, folder.as_posix(), caption.start, caption.end, caption.text)
            for caption in sorted(found, key=lambda caption: caption.start)
            if wanted in _plain(caption.text)
        ]
    return Found(tuple(matches), len(folders), tuple(unreadable))
