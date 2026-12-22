from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from reelskit.delivery import settings
from reelskit.delivery.profiles import AUTO
from reelskit.motion import spec as motion
from reelskit.project.margins import Element, violations
from reelskit.standards import MAX_DURATION_S, MIN_DURATION_S, TARGET_LUFS

REQUIRED_KEYS = ("slug", "format", "resolution", "fps", "duration_s", "loudness_lufs", "elements")


def default_config(slug: str, content: str = AUTO, platform: str = "all") -> dict[str, Any]:
    return {
        "slug": slug,
        "format": "9:16",
        "content": content,
        "platform": platform,
        "resolution": AUTO,
        "fps": AUTO,
        "quality": "standard",
        "duration_s": 30,
        "loudness_lufs": int(TARGET_LUFS),
        "elements": [],
        "lines": [],
    }


def validate_config(config: dict[str, Any]) -> list[str]:
    if missing := [f"missing field: {key}" for key in REQUIRED_KEYS if key not in config]:
        return missing
    errors: list[str] = []
    if config["format"] != "9:16":
        errors.append("format must be 9:16")
    errors += settings.problems(config)
    duration = config["duration_s"]
    if not isinstance(duration, (int, float)) or not MIN_DURATION_S <= duration <= MAX_DURATION_S:
        errors.append(f"duration_s must be a number from {MIN_DURATION_S} to {MAX_DURATION_S}")
    if not isinstance(config["elements"], list):
        errors.append("elements must be a list")
    return errors


def margin_problems(config: dict[str, Any]) -> list[str]:
    elements: list[Element] = []
    for raw in config["elements"]:
        try:
            elements.append(Element(name=str(raw["name"]), x=float(raw["x"]), width=float(raw["width"])))
        except (KeyError, TypeError, ValueError) as error:
            return [f"invalid element {raw!r}: {error}"]
    return violations(elements)


def _motion_problems(path: Path) -> list[str]:
    if not path.is_file():
        return []
    try:
        return motion.problems(motion.load_spec(path), Path.cwd())
    except ValueError as error:
        return [str(error)]


def check_project(project_dir: Path) -> list[str]:
    """Return every problem found in the project's configuration files."""
    path = project_dir / "data" / "reel.json"
    if not path.exists():
        return [f"missing file: {path}"]
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        return [f"invalid JSON: {error}"]
    problems = validate_config(config) or margin_problems(config)
    return problems + _motion_problems(path.with_name("motion.json"))
