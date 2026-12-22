from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from reelskit.standards import TARGET_LUFS

CHAR_WIDTH_RATIO = 0.56
REQUIRED_KEYS = ("duration_s", "size", "background", "font", "scenes")
_HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")


def is_hex_color(value: str) -> bool:
    return _HEX_COLOR.match(value) is not None


@dataclass(frozen=True, slots=True)
class Box:
    x: int
    y: int
    w: int
    h: int
    color: str

    def __post_init__(self) -> None:
        if not is_hex_color(self.color):
            raise ValueError(f"invalid box color: {self.color}")
        if self.w <= 0 or self.h <= 0:
            raise ValueError("a box needs a positive width and height")


@dataclass(frozen=True, slots=True)
class Logo:
    x: int
    y: int
    w: int


@dataclass(frozen=True, slots=True)
class Scene:
    start: float
    end: float
    text: str
    size: int = 96
    color: str = "#FFFFFF"
    y: int = 860
    fade_s: float = 0.4
    font: str | None = None
    boxes: tuple[Box, ...] = ()
    logo: Logo | None = None

    def __post_init__(self) -> None:
        if not 0 <= self.start < self.end:
            raise ValueError(f"scene '{self.text[:20]}': start must be lower than end")
        if not self.text.strip():
            raise ValueError("scene text cannot be empty")
        if not is_hex_color(self.color):
            raise ValueError(f"invalid color: {self.color}")

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Scene:
        boxes = tuple(Box(**box) for box in data.get("boxes", ()))
        logo = Logo(**data["logo"]) if data.get("logo") else None
        return cls(**{**data, "boxes": boxes, "logo": logo})

    @property
    def lines(self) -> list[str]:
        return self.text.splitlines()

    def estimated_width(self) -> float:
        """Estimate the widest line in pixels from the average glyph width."""
        return max(map(len, self.lines)) * self.size * CHAR_WIDTH_RATIO


@dataclass(frozen=True, slots=True)
class FilmSpec:
    duration_s: float
    fps: int
    size: tuple[int, int]
    background: str
    font: str
    scenes: tuple[Scene, ...]
    provider: str = "ffmpeg"
    audio_lufs: float = TARGET_LUFS
    logo: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FilmSpec:
        if missing := [key for key in REQUIRED_KEYS if key not in data]:
            raise ValueError(f"film.json is missing: {', '.join(missing)}")
        try:
            scenes = tuple(Scene.from_dict(raw) for raw in data["scenes"])
        except TypeError as error:
            raise ValueError(f"invalid scene: {error}") from error
        return cls(
            duration_s=float(data["duration_s"]),
            fps=int(data.get("fps", 30)),
            size=tuple(data["size"]),
            background=str(data["background"]),
            font=str(data["font"]),
            scenes=scenes,
            provider=str(data.get("provider", "ffmpeg")),
            audio_lufs=float(data.get("audio_lufs", TARGET_LUFS)),
            logo=str(data["logo"]) if data.get("logo") else None,
        )

    def scaled(self, factor: float) -> FilmSpec:
        """Return the film with every position and font size multiplied, so that text stays sharp at any size."""

        def grow(value: int) -> int:
            return round(value * factor)

        scenes = tuple(
            replace(
                scene,
                size=grow(scene.size),
                y=grow(scene.y),
                boxes=tuple(Box(grow(box.x), grow(box.y), grow(box.w), grow(box.h), box.color) for box in scene.boxes),
                logo=Logo(grow(scene.logo.x), grow(scene.logo.y), grow(scene.logo.w)) if scene.logo else None,
            )
            for scene in self.scenes
        )
        return replace(self, size=(grow(self.size[0]), grow(self.size[1])), scenes=scenes)

    @property
    def fonts(self) -> dict[str, str]:
        """Map each font path to its file name inside the render directory."""
        paths = dict.fromkeys([self.font, *(scene.font for scene in self.scenes if scene.font)])
        return {path: f"font{index}.ttf" for index, path in enumerate(paths)}


def load_spec(path: Path) -> FilmSpec:
    return FilmSpec.from_dict(json.loads(path.read_text(encoding="utf-8")))
