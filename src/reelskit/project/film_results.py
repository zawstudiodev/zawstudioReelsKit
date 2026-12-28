"""Views of published films from the CSV files of the platforms, kept in ``work/`` next to facts about the films."""

from __future__ import annotations

import contextlib
import csv
import io
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from urllib.parse import urlsplit

from reelskit.delivery import settings
from reelskit.film.spec import load_spec
from reelskit.project import beats, captions, workspace
from reelskit.project.config import film_length
from reelskit.project.overview import is_project
from reelskit.project.scaffold import run_folder
from reelskit.schema import build, read_object

STORE = workspace.WORK / "analytics" / "results.json"
COLUMNS = {
    "title": ("title", "video title", "post title", "caption", "description"),
    "link": ("link", "video link", "url", "video url", "post url", "permalink"),
    "views": ("views", "video views", "total views", "plays"),
    "watch": ("average watch time", "average view duration", "avg. watch time", "average time watched"),
    "shares": ("shares", "total shares"),
}
_SITES = {
    "youtube.com": "youtube",
    "youtu.be": "youtube",
    "tiktok.com": "tiktok",
    "instagram.com": "instagram",
    "facebook.com": "facebook",
}
_SHORTEST_PART = 4


@dataclass(frozen=True, slots=True)
class Row:
    """One published video. ``project`` is the folder name in ``work/projects``, empty when nobody named one."""

    platform: str
    title: str
    link: str
    views: int
    watch_s: float | None = None
    shares: int | None = None
    project: str = ""

    @property
    def key(self) -> tuple[str, str]:
        return self.platform, self.link or self.title


@dataclass(frozen=True, slots=True)
class Store:
    rows: tuple[Row, ...] = ()


@dataclass(frozen=True, slots=True)
class Facts:
    """What the files of a project say now. A part that they do not say is None."""

    length_s: float | None = None
    first_text_s: float | None = None
    scenes: int | None = None
    bpm: float | None = None


def _decode(path: Path) -> str:
    data = path.read_bytes()
    try:
        return data.decode("utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError(f"{path.name}: is not saved as UTF-8, save it again with the UTF-8 encoding") from None


def _headers(found: Sequence[str], chosen: Mapping[str, str], name: str) -> dict[str, str]:
    by_name = {header.strip().casefold(): header for header in found}
    columns = {}
    for column, header in chosen.items():
        if column not in COLUMNS:
            raise ValueError(f"--column takes NAME=HEADER, where NAME is one of: {', '.join(COLUMNS)}")
        if header.strip().casefold() not in by_name:
            raise ValueError(f"--column {column}={header} names a column that {name} does not have")
        columns[column] = by_name[header.strip().casefold()]
    for column, names in COLUMNS.items():
        if column not in columns and (known := next((by_name[item] for item in names if item in by_name), None)):
            columns[column] = known
    if "views" not in columns:
        raise ValueError(f"found no column with the views in {name}, name it with --column views=HEADER")
    if "title" not in columns and "link" not in columns:
        raise ValueError(f"found no column with the title or the link in {name}, name one with --column title=HEADER")
    return columns


def _count(text: str) -> int | None:
    digits = "".join(text.split())
    if not re.fullmatch(r"\d+|\d{1,3}([.,]\d{3})+", digits):
        return None
    return int(digits.replace(".", "").replace(",", ""))


def _seconds(text: str) -> float | None:
    value = text.strip().removesuffix("s").strip().replace(",", ".")
    if not re.fullmatch(r"(\d+:){0,2}\d+(\.\d+)?", value):
        return None
    total = 0.0
    for part in value.split(":"):
        total = total * 60 + float(part)
    return total


def _site(link: str) -> str:
    try:
        host = urlsplit(link).hostname or ""
    except ValueError:
        return "unknown"
    return next((name for site, name in _SITES.items() if host == site or host.endswith(f".{site}")), "unknown")


def read_export(path: Path, platform: str | None, chosen: Mapping[str, str]) -> list[Row]:
    """Read the videos of a CSV file. A row without a title and a link, such as a total, is left out."""
    text = _decode(path)
    first = text.partition("\n")[0]
    reader = csv.DictReader(io.StringIO(text), delimiter=max(",;\t", key=first.count))
    columns = _headers(reader.fieldnames or (), chosen, path.name)
    rows = []
    for number, line in enumerate(reader, 2):
        values = {column: (line.get(header) or "").strip() for column, header in columns.items()}
        title, link = values.get("title", ""), values.get("link", "")
        if not title and not link:
            continue
        views = _count(values["views"])
        if views is None:
            raise ValueError(f"row {number} of {path.name}: '{values['views']}' is not a number of views")
        watch, shares = values.get("watch", ""), values.get("shares", "")
        watched = _seconds(watch) if watch.strip("-") else None
        if watch.strip("-") and watched is None:
            raise ValueError(f"row {number} of {path.name}: '{watch}' is not a watch time")
        shared = _count(shares) if shares.strip("-") else None
        if shares.strip("-") and shared is None:
            raise ValueError(f"row {number} of {path.name}: '{shares}' is not a number of shares")
        rows.append(Row(platform or _site(link), title, link, views, watched, shared))
    if not rows:
        raise ValueError(f"there is no video in {path.name}")
    return rows


def projects() -> list[str]:
    home = Path.cwd() / workspace.PROJECTS
    return sorted(folder.name for folder in home.iterdir() if is_project(folder)) if home.is_dir() else []


def _plain(text: str) -> str:
    return "".join(filter(str.isalnum, text.casefold()))


def candidates(row: Row, names: Sequence[str]) -> tuple[str | None, list[str]]:
    """Return the project that the title names, or else the projects with a similar name."""
    title = _plain(row.title)
    same = [name for name in names if title and _plain(name) == title]
    if len(same) == 1:
        return same[0], []
    near = []
    for name in names:
        plain = _plain(name)
        short, long = sorted((plain, title), key=len)
        if len(short) >= _SHORTEST_PART and short in long:
            near.append(name)
    return None, same or near


def known(row: Row, stored: Sequence[Row]) -> str:
    """Return the project that an earlier import gave this video, also on another platform by its title."""
    assigned = [old for old in stored if old.project]
    same_video = (old.project for old in assigned if old.key == row.key)
    same_title = (old.project for old in assigned if row.title and old.title == row.title)
    return next(same_video, "") or next(same_title, "")


def apply_matches(rows: Sequence[Row], matches: Sequence[str], names: Sequence[str]) -> list[Row]:
    result = list(rows)
    for match in matches:
        text, _, name = match.rpartition("=")
        if not text or name not in names:
            raise ValueError(f"--match {match} must be TITLE=PROJECT or LINK=PROJECT with a project in work/projects")
        hits = [index for index, row in enumerate(result) if text in (row.title, row.link)]
        if not hits:
            raise ValueError(f"--match {match} names a video that is not in the file")
        for index in hits:
            result[index] = replace(result[index], project=name)
    return result


def load() -> list[Row]:
    path = Path.cwd() / STORE
    return list(build(Store, read_object(path), path.name).rows) if path.is_file() else []


def save(new: Sequence[Row]) -> None:
    """Add the rows. A video that was imported before gets its new numbers."""
    merged = {row.key: row for row in (*load(), *new)}
    path = Path.cwd() / STORE
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(asdict(Store(tuple(merged.values()))), ensure_ascii=False, indent=2)
    path.write_text(text + "\n", encoding="utf-8")


def _film_texts(project: Path) -> tuple[int | None, float | None]:
    """Return the number of scenes and the time of the first text of a text film."""
    path = settings.engine_file(project)
    if path is None or path.name == "motion.json":
        return None, None
    spec = load_spec(path)
    if spec.composition is not None:
        return None, None
    starts = [block.start or 0.0 for block in spec.blocks.values() if not block.fine_print]
    if spec.captions:
        starts += [item.start for item in captions.load(run_folder(project) / spec.captions.file)]
    return len(spec.scenes), min(starts, default=None)


def facts(name: str) -> Facts:
    project = Path.cwd() / workspace.PROJECTS / name
    found: dict[str, float | None] = {}
    with contextlib.suppress(OSError, ValueError):
        found["length_s"] = film_length(project)
    with contextlib.suppress(OSError, ValueError):
        found["scenes"], found["first_text_s"] = _film_texts(project)
    with contextlib.suppress(OSError, ValueError):
        found["bpm"] = beats.load(project).bpm
    return build(Facts, {key: value for key, value in found.items() if value is not None}, name)
