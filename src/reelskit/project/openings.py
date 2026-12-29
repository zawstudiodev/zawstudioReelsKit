from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from reelskit.schema import SpecError, read_object
from reelskit.standards import OPENINGS_MAX, OPENINGS_MIN

FILE = Path("data") / "openings.json"
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")


@dataclass(frozen=True, slots=True)
class Opening:
    name: str
    params: Mapping[str, Any]


def _opening(entry: Any, place: str) -> Opening:
    if not isinstance(entry, dict) or set(entry) != {"name", "params"}:
        raise SpecError([f'{place}: must be an object with "name" and "params"'])
    name, values = entry["name"], entry["params"]
    if not isinstance(name, str) or not _NAME.fullmatch(name):
        raise SpecError([f"{place}: name may have only the letters A to Z, digits, - and _"])
    if not isinstance(values, dict) or not values:
        raise SpecError([f"{place}: params must be an object with at least one value"])
    return Opening(name, values)


def load(project: Path) -> tuple[Opening, ...]:
    path = project / FILE
    if not path.is_file():
        raise FileNotFoundError(f"there is no {path}, list the openings to compare in it, see the documentation")
    listed = read_object(path).get("openings")
    if not isinstance(listed, list) or not OPENINGS_MIN <= len(listed) <= OPENINGS_MAX:
        raise SpecError([f'{FILE.name}: "openings" must list from {OPENINGS_MIN} to {OPENINGS_MAX} openings'])
    found = tuple(_opening(entry, f"{FILE.name}: opening {number}") for number, entry in enumerate(listed, start=1))
    if len({opening.name.casefold() for opening in found}) != len(found):
        raise SpecError([f"{FILE.name}: two openings have the same name"])
    return found
