"""Writes the title, language and chapters of a film into its file, and reads them back."""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from reelskit.delivery.output import replacing
from reelskit.delivery.runner import run_ffmpeg
from reelskit.standards import CHAPTERS_FROM_S

PROJECT_MARK = "reels project: "
TAG_FIELDS = ("title", "author", "description", "date")
_MP4_NAMES = {"title": "title", "author": "artist", "description": "description", "date": "date"}
_PAIRS = (
    "ar:ara bg:bul cs:ces da:dan de:deu el:ell en:eng es:spa et:est fi:fin fr:fra he:heb hi:hin "
    "hr:hrv hu:hun id:ind it:ita ja:jpn ko:kor lt:lit lv:lav nb:nob nl:nld no:nor pl:pol pt:por "
    "ro:ron ru:rus sk:slk sl:slv sr:srp sv:swe th:tha tr:tur uk:ukr vi:vie zh:zho "
)
_LANGUAGES = dict(pair.split(":") for pair in _PAIRS.split())


@dataclass(frozen=True, slots=True)
class Chapter:
    start: float
    end: float
    title: str


@dataclass(frozen=True, slots=True)
class Tags:
    """What goes into a film file. ``values`` holds the filled tag fields of ``reel.json``."""

    values: Mapping[str, str]
    language: str = ""
    chapters: tuple[Chapter, ...] = ()

    def __bool__(self) -> bool:
        return bool(self.values or self.language or self.chapters)


def language_code(text: str) -> str:
    """Return the three-letter code that MP4 files use for a code such as ``pl`` or ``pol``."""
    code = text.lower()
    if code in _LANGUAGES:
        return _LANGUAGES[code]
    if len(code) == 3 and code.isascii() and code.isalpha():
        return code
    raise ValueError(f"language must be a code such as pl or pol, not '{text}'")


def field_problems(config: Mapping[str, Any]) -> list[str]:
    problems = []
    if isinstance(language := config.get("language"), str) and language:
        try:
            language_code(language)
        except ValueError as error:
            problems.append(str(error))
    if isinstance(day := config.get("date"), str) and day:
        try:
            date.fromisoformat(day)
        except ValueError:
            problems.append(f"date must be a date such as 2026-12-31, not '{day}'")
    return problems


def project_tags(config: Mapping[str, Any], chapters: Sequence[Chapter] = ()) -> Tags:
    """Take only what the user filled in. The name of the project is added next to it, never a path."""
    values = {name: str(config[name]).strip() for name in TAG_FIELDS if str(config.get(name, "")).strip()}
    language = str(config.get("language", "")).strip()
    tags = Tags(values, language_code(language) if language else "", tuple(chapters))
    if tags and (slug := str(config.get("slug", "")).strip()):
        return Tags(values | {"project": slug}, tags.language, tags.chapters)
    return tags


def chapters_of(scenes: Sequence[tuple[float, str]], duration: float) -> tuple[Chapter, ...]:
    """Make chapters of the named scenes of a long film, from each name to the next one."""
    if duration <= CHAPTERS_FROM_S:
        return ()
    starts = [(start, name.strip()) for start, name in scenes if name.strip()]
    if len(starts) < 2:
        return ()
    starts[0] = (0.0, starts[0][1])
    ends = [start for start, _ in starts[1:]] + [duration]
    return tuple(Chapter(start, end, name) for (start, name), end in zip(starts, ends, strict=True))


def _escaped(text: str) -> str:
    for char in ("\\", "=", ";", "#", "\n"):
        text = text.replace(char, f"\\{char}")
    return text.replace("\r", "")


def _document(tags: Tags) -> str:
    lines = [";FFMETADATA1"]
    for name, value in tags.values.items():
        if name == "project":
            lines.append(f"comment={_escaped(PROJECT_MARK + value)}")
        else:
            lines.append(f"{_MP4_NAMES[name]}={_escaped(value)}")
    for chapter in tags.chapters:
        start, end = round(chapter.start * 1000), round(chapter.end * 1000)
        lines += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={start}", f"END={end}", f"title={_escaped(chapter.title)}"]
    return "\n".join(lines) + "\n"


def write(file: Path, tags: Tags | None) -> None:
    """Replace the file by a copy with these tags, or with none at all for None. Picture and sound stay as they are."""
    with replacing(file) as out:
        arguments: list[str | Path] = ["-i", file]
        if tags is None:
            arguments += ["-map_metadata", "-1", "-map_chapters", "-1", "-fflags", "+bitexact"]
        else:
            document = out.with_name("tags.txt")
            document.write_text(_document(tags), encoding="utf-8", newline="\n")
            arguments += ["-f", "ffmetadata", "-i", document, "-map_metadata", "1", "-map_chapters", "1"]
            if tags.language:
                arguments += ["-metadata:s:a:0", f"language={tags.language}"]
        run_ffmpeg(*arguments, "-map", "0:v", "-map", "0:a?", "-c", "copy", "-movflags", "+faststart", out)


def read(file: Path) -> dict[str, Any]:
    """Return what ffprobe knows about the file."""
    if not file.is_file():
        raise FileNotFoundError(f"no such file: {file}")
    if shutil.which("ffprobe") is None:
        raise RuntimeError("ffprobe was not found in PATH. Install ffmpeg and try again.")
    command = ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-show_chapters", "-of", "json"]
    result = subprocess.run([*command, str(file.resolve())], capture_output=True, check=False)
    if result.returncode != 0:
        raise ValueError(f"{file.name} is not a film or a sound that ffmpeg can read")
    data: dict[str, Any] = json.loads(result.stdout)
    return data
