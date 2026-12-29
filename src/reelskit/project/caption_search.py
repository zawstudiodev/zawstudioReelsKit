"""Finds a sentence in the captions, scripts and post texts of every project."""

from __future__ import annotations

import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from reelskit.delivery.post_text import POST_TEXT
from reelskit.project import captions
from reelskit.project.overview import is_project
from reelskit.project.scaffold import run_folder
from reelskit.schema import read_object


@dataclass(frozen=True, slots=True)
class Match:
    project: str
    folder: str
    start: float | None
    end: float | None
    text: str
    source: str = "captions"


@dataclass(frozen=True, slots=True)
class Found:
    """``unreadable`` holds the projects with a file that cannot be read, with the reason."""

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


def _caption_texts(project: Path) -> Iterator[tuple[float | None, float | None, str]]:
    file = caption_file(project)
    found = list(map(captions.unmarked, captions.load(file))) if file.is_file() else []
    for caption in sorted(found, key=lambda caption: caption.start):
        yield caption.start, caption.end, caption.text


def _scene_texts(path: Path) -> Iterator[tuple[float | None, float | None, str]]:
    content = read_object(path)
    for key, times in (("scenes", ("start", "end")), ("descriptions", ("at", None))):
        items = content.get(key)
        for item in items if isinstance(items, list) else []:
            if isinstance(item, dict) and isinstance(item.get("text"), str):
                start, end = (item.get(name) if name else None for name in times)
                yield (
                    start if isinstance(start, int | float) else None,
                    end if isinstance(end, int | float) else None,
                    item["text"],
                )


def _lines(path: Path) -> Iterator[tuple[float | None, float | None, str]]:
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if line.strip():
            yield None, None, line.strip()


def _sources(project: Path) -> Iterator[tuple[str, Iterator[tuple[float | None, float | None, str]]]]:
    """Name every file with words of the film or its post, with the texts in it."""
    yield "captions", _caption_texts(project)
    for name in ("data/film.json", "data/description.json"):
        if (project / name).is_file():
            yield name, _scene_texts(project / name)
    posts = sorted(path.name for path in project.glob("publish.*.md"))
    for name in ("brief.md", POST_TEXT, *posts, "alt.md"):
        if (project / name).is_file():
            yield name, _lines(project / name)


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
            for source, texts in _sources(folder):
                try:
                    matches += [
                        Match(folder.name, folder.as_posix(), start, end, found, source)
                        for start, end, found in texts
                        if wanted in _plain(found)
                    ]
                except (OSError, ValueError, RecursionError) as error:
                    reason = str(error)
                    unreadable.append((folder.name, reason if source in reason else f"{source}: {reason}"))
        except (OSError, ValueError, RecursionError) as error:
            unreadable.append((folder.name, str(error)))
    return Found(tuple(matches), len(folders), tuple(unreadable))
