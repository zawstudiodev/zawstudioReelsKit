"""Series of films that share files, numbers and a plan, described in ``series/<name>/series.json``.

The files of ``shared/`` go into every new episode. A published episode changes only when its name is given.
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from collections.abc import Collection
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from statistics import median
from typing import Any

from reelskit.project.config import film_length
from reelskit.project.results import finished_film
from reelskit.project.scaffold import path_from_run_folder, write_json
from reelskit.project.status import read_status
from reelskit.schema import SpecError, read_object
from reelskit.sound.loudness import NoSoundTrackError
from reelskit.sound.meter import NoLoudnessError, measure
from reelskit.standards import LOUDNESS_TOLERANCE_LU, SERIES_LENGTH_SPREAD_S

FILE_NAME = "series.json"
SHARED = "shared"
DEFAULT_PATTERN = "{series}-{number:02}"
PLANNED = "planned"
PUBLISHED = "published"
_NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_PARTS = ("assets", "data", "film")
_TEXT = frozenset({".css", ".html", ".js", ".json", ".md", ".svg", ".txt"})
_LOOK = frozenset({".css", ".html", ".js", ".svg"})
_COLOR = re.compile(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
_FONT = re.compile(r"font-family\s*:\s*([^;}\n]+)")


def home_of(projects_root: Path) -> Path:
    return projects_root.parent / "series"


@dataclass(slots=True)
class Series:
    name: str
    folder: Path
    content: dict[str, Any]

    @property
    def episodes(self) -> list[dict[str, Any]]:
        episodes: list[dict[str, Any]] = self.content["episodes"]
        return episodes

    def save(self) -> None:
        write_json(self.folder / FILE_NAME, self.content)

    def shared_files(self) -> list[str]:
        """List the shared files. Only files of the sources of a project may be shared."""
        root = self.folder / SHARED
        found = sorted(path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file())
        if outside := [name for name in found if PurePosixPath(name).parts[0] not in _PARTS]:
            raise SpecError([f"{SHARED}/{outside[0]}: shared files go to {', '.join(_PARTS)} of a project"])
        return found


def create(home: Path, name: str, theme: str) -> Series:
    if not _NAME.match(name):
        raise ValueError("a series name may contain only lowercase letters, digits and hyphens, e.g. `tips`")
    folder = home / name
    if (folder / FILE_NAME).exists():
        raise FileExistsError(f"the series already exists: {folder}")
    (folder / SHARED / "film").mkdir(parents=True, exist_ok=True)
    content = {"theme": theme, "opening": "", "ending": "", "name": DEFAULT_PATTERN, "episodes": []}
    series = Series(name, folder, content)
    series.save()
    return series


def load(home: Path, name: str | None) -> Series:
    """Read one series. Without a name there must be only one."""
    names = sorted(path.parent.name for path in home.glob(f"*/{FILE_NAME}"))
    if name is None and len(names) == 1:
        name = names[0]
    if name not in names:
        known = f"known: {', '.join(names)}" if names else "create one with `reels series new tips`"
        problem = "name the series" if name is None else f"there is no series {name}"
        raise ValueError(f"{problem}, {known}")
    content = read_object(home / name / FILE_NAME)
    episodes = content.get("episodes")
    numbers = [e.get("number") for e in episodes if isinstance(e, dict)] if isinstance(episodes, list) else None
    if numbers is None or len(numbers) != len(content["episodes"]) or not all(type(n) is int for n in numbers):
        raise SpecError([f"{name}/{FILE_NAME}: episodes must be a list of objects with a whole number each"])
    if len(set(numbers)) != len(numbers):
        raise SpecError([f"{name}/{FILE_NAME}: two episodes have the same number"])
    return Series(name, home / name, content)


def next_episode(series: Series) -> dict[str, Any]:
    """Return the first planned episode without a project, or add one after the last number."""
    waiting = [episode for episode in series.episodes if not episode.get("project")]
    if waiting:
        return min(waiting, key=lambda episode: episode["number"])
    number = max((episode["number"] for episode in series.episodes), default=0) + 1
    episode = {"number": number, "title": "", "status": PLANNED, "planned": ""}
    series.episodes.append(episode)
    return episode


def episode_name(series: Series, number: int) -> str:
    pattern = str(series.content.get("name") or DEFAULT_PATTERN)
    try:
        return pattern.format(series=series.name, number=number)
    except (LookupError, ValueError) as error:
        raise SpecError([f"{series.name}/{FILE_NAME}: name may use only {{series}} and {{number}}"]) from error


def _filled(series: Series, episode: dict[str, Any], project: Path, name: str) -> bytes:
    source = series.folder / SHARED / name
    if source.suffix.lower() not in _TEXT:
        return source.read_bytes()
    values = {
        "series": series.name,
        "number": str(episode["number"]),
        "title": str(episode.get("title", "")),
        "slug": project.name,
        "project": path_from_run_folder(project),
    }
    content = source.read_bytes()
    for key, value in values.items():
        content = content.replace(f"{{{{{key}}}}}".encode(), value.encode())
    return content


def _digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def join(series: Series, episode: dict[str, Any], project: Path) -> list[str]:
    """Copy the shared files into a new project, name it in the plan and return the copied files."""
    copied = {}
    for name in series.shared_files():
        content = _filled(series, episode, project, name)
        _write(project / name, content)
        copied[name] = _digest(content)
    episode.update(project=project.name, copied=copied)
    title = f": {episode['title']}" if episode.get("title") else ""
    with (project / "brief.md").open("a", encoding="utf-8") as brief:
        brief.write(f"\nSeries: {series.name}, episode {episode['number']}{title}\n")
    series.save()
    return list(copied)


def status_of(projects_root: Path, episode: dict[str, Any]) -> str:
    project = episode.get("project")
    found = read_status(projects_root / project) if project else None
    return found or str(episode.get("status") or PLANNED)


@dataclass(frozen=True, slots=True)
class Change:
    """A shared file that differs in an episode. ``held`` says why it stays as it is."""

    project: str
    file: str
    held: str = ""


def update(series: Series, projects_root: Path, include: Collection[str] = (), apply: bool = False) -> list[Change]:
    """Offer the changed shared files to the episodes, and write them only when ``apply`` is set."""
    files = series.shared_files()
    changes = []
    for episode in sorted(series.episodes, key=lambda item: item["number"]):
        project = projects_root / str(episode.get("project") or "")
        if not episode.get("project") or not project.is_dir():
            continue
        published = status_of(projects_root, episode) == PUBLISHED
        copied: dict[str, str] = episode.setdefault("copied", {})
        for name in files:
            content = _filled(series, episode, project, name)
            current = (project / name).read_bytes() if (project / name).is_file() else None
            if current == content:
                continue
            held = ""
            if project.name not in include:
                if published:
                    held = "published"
                elif current is not None and _digest(current) != copied.get(name):
                    held = "changed by hand"
            changes.append(Change(project.name, name, held))
            if apply and not held:
                _write(project / name, content)
                copied[name] = _digest(content)
    if apply:
        series.save()
    return changes


@dataclass(frozen=True, slots=True)
class Traits:
    number: int
    project: str
    loudness_lufs: float | None
    length_s: float | None
    colors: list[str] = field(default_factory=list)
    fonts: list[str] = field(default_factory=list)


def _loudness(project: Path) -> float | None:
    film = finished_film(project)
    if not film.is_file():
        return None
    try:
        return measure(film).integrated
    except (NoSoundTrackError, NoLoudnessError):
        return None


def _look(project: Path) -> tuple[list[str], list[str]]:
    colors: set[str] = set()
    fonts: set[str] = set()
    pages = [path for path in (project / "film").rglob("*") if path.suffix.lower() in _LOOK]
    data = [project / "data" / "film.json", project / "data" / "motion.json"]
    for path in [*pages, *data]:
        if "vendor" in path.parts or not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        colors.update(color.lower() for color in _COLOR.findall(text))
        fonts.update(" ".join(found.split()) for found in _FONT.findall(text))
        if path.name == "film.json" and (font := read_object(path).get("font")):
            fonts.add(str(font))
    return sorted(colors), sorted(fonts)


def traits(series: Series, projects_root: Path) -> list[Traits]:
    found = []
    for episode in sorted(series.episodes, key=lambda item: item["number"]):
        project = projects_root / str(episode.get("project") or "")
        if episode.get("project") and project.is_dir():
            colors, fonts = _look(project)
            found.append(
                Traits(episode["number"], project.name, _loudness(project), film_length(project), colors, fonts)
            )
    return found


def differences(episodes: list[Traits]) -> list[str]:
    """List the episodes that differ from most of the series."""
    problems: list[str] = []
    for label, unit, limit, values in (
        ("loudness", "LUFS", LOUDNESS_TOLERANCE_LU, {e.project: e.loudness_lufs for e in episodes}),
        ("length", "s", SERIES_LENGTH_SPREAD_S, {e.project: e.length_s for e in episodes}),
    ):
        known = {name: value for name, value in values.items() if value is not None}
        if len(known) > 1:
            middle = median(known.values())
            problems += [
                f"{name}: {label} {value:g} {unit}, the series has {middle:g} {unit}"
                for name, value in known.items()
                if abs(value - middle) > limit
            ]
    for label, sets in (
        ("colors", {e.project: tuple(e.colors) for e in episodes}),
        ("fonts", {e.project: tuple(e.fonts) for e in episodes}),
    ):
        if len(sets) > 1:
            usual = Counter(sets.values()).most_common(1)[0][0]
            for name, own in sets.items():
                if own != usual:
                    extra, missing = sorted(set(own) - set(usual)), sorted(set(usual) - set(own))
                    parts = [
                        f"{word} {', '.join(items)}" for word, items in (("adds", extra), ("lacks", missing)) if items
                    ]
                    problems.append(f"{name}: {label} {' and '.join(parts)}")
    return problems
