"""Compare what the scenes of a storyboard need with the tags of the assets that the workspace has."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from reelskit.project.assets import AssetRecord, load_manifest
from reelskit.schema import SpecError, read_object

STORYBOARD = Path("data") / "storyboard.json"
FOUND, POSSIBLE, MISSING = "found", "possible", "missing"
_FILLERS = frozenset({"a", "an", "and", "of", "on", "the", "with"})


@dataclass(frozen=True)
class Shot:
    """One thing that the storyboard needs, the assets that fit it and the longest scene that shows it."""

    need: str
    status: str
    assets: tuple[str, ...]
    scenes: tuple[str, ...]
    seconds: float


def _words(text: str) -> frozenset[str]:
    """Return the words of a tag or a need, without small words and the plural ``s`` of English."""
    words = re.findall(r"[^\W_]+", text.casefold())
    return frozenset(word[:-1] if len(word) > 3 and word.endswith("s") else word for word in words) - _FILLERS


def match(need: str, records: Sequence[AssetRecord]) -> tuple[str, tuple[str, ...]]:
    """Return ``found`` when the tags of an asset have every word of the need, ``possible`` when they share one."""
    wanted = _words(need)
    tagged = [(record.path, frozenset().union(*map(_words, record.tags))) for record in records]
    for status, fits in ((FOUND, wanted.issubset), (POSSIBLE, lambda words: not wanted.isdisjoint(words))):
        if paths := tuple(path for path, words in tagged if wanted and fits(words)):
            return status, paths
    return MISSING, ()


def _scene(entry: object, number: int) -> tuple[str, float, list[str]]:
    where = f"storyboard.json: scene {number}"
    if not isinstance(entry, dict):
        raise SpecError([f"{where} must be an object"])
    title, seconds, needs = entry.get("title", str(number)), entry.get("duration_s"), entry.get("needs", [])
    if isinstance(seconds, bool) or not isinstance(seconds, int | float) or seconds <= 0:
        raise SpecError([f"{where}: duration_s must be a number above 0"])
    if not isinstance(needs, list) or not all(isinstance(need, str) and _words(need) for need in needs):
        raise SpecError([f"{where}: needs must be a list of texts"])
    return str(title), float(seconds), needs


def read_storyboard(project: Path) -> list[tuple[str, float, list[str]]]:
    path = project / STORYBOARD
    if not path.is_file():
        raise FileNotFoundError(f'{path} is missing, add {{"scenes": [{{"duration_s": 3, "needs": ["logo"]}}]}}')
    scenes: Any = read_object(path).get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise SpecError(["storyboard.json: scenes must be a list with at least one scene"])
    return [_scene(entry, number) for number, entry in enumerate(scenes, 1)]


def shots(project: Path, asset_folders: Sequence[Path]) -> list[Shot]:
    records = [record for folder in asset_folders for record in load_manifest(folder)]
    needed: dict[str, tuple[str, list[str], float]] = {}
    for title, seconds, needs in read_storyboard(project):
        for need in needs:
            first, titles, longest = needed.get(need.casefold(), (need, [], 0.0))
            needed[need.casefold()] = first, [*titles, title], max(longest, seconds)
    return [Shot(need, *match(need, records), tuple(titles), seconds) for need, titles, seconds in needed.values()]


def plan(missing: Sequence[Shot], shape: str) -> str:
    """Return a shooting plan in Markdown, one line for each shot."""
    lines = [
        f"- [ ] {shot.need}: {shot.seconds:g} s or longer, {shape}, for {', '.join(dict.fromkeys(shot.scenes))}"
        for shot in missing
    ]
    return "\n".join(["# Shooting plan", "", *lines]) + "\n"
