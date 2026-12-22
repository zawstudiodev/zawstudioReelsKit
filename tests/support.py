from __future__ import annotations

from pathlib import Path
from typing import Any

from reelskit.film.spec import FilmSpec

ROOT = Path(__file__).resolve().parents[1]
FONT = "fonts/Main.ttf"


def film_spec(**changes: Any) -> FilmSpec:
    data: dict[str, Any] = {
        "duration_s": 15,
        "fps": 30,
        "size": [1080, 1920],
        "background": "#0B0B0F",
        "font": FONT,
        "scenes": [
            {"start": 0, "end": 4, "text": "ZAWStudio", "size": 120, "y": 800},
            {"start": 4, "end": 10, "text": "Service 1", "size": 90, "y": 900},
        ],
    }
    return FilmSpec.from_dict(data | changes)


def scene(**changes: Any) -> dict[str, Any]:
    return {"start": 0, "end": 2, "text": "A"} | changes


def touch(path: Path, content: bytes = b"x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path
