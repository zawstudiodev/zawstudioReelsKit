"""What the owner says about a project, saved in ``status.json``: its status and publishing date. Nothing is sent."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from reelskit.schema import SpecError, read_object

OWNER_STATUSES = ("draft", "review", "approved", "published")
FILE_NAME = "status.json"
PUBLISH_ON = "publish_on"


def parse_date(text: str) -> date:
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return date.fromisoformat(text)
    raise ValueError(f"not a date in the form YYYY-MM-DD: {text}")


def _read(project: Path) -> dict[str, Any]:
    path = project / FILE_NAME
    return read_object(path) if path.exists() else {}


def read_status(project: Path) -> str | None:
    record = _read(project)
    status = record.get("status")
    if status is None and (not (project / FILE_NAME).exists() or PUBLISH_ON in record):
        return None
    if status not in OWNER_STATUSES:
        raise SpecError([f"{FILE_NAME}: status must be one of {', '.join(OWNER_STATUSES)}"])
    return str(status)


def read_publish_on(project: Path) -> date | None:
    value = _read(project).get(PUBLISH_ON)
    if value is None:
        return None
    try:
        return parse_date(str(value))
    except ValueError:
        raise SpecError([f"{FILE_NAME}: {PUBLISH_ON} must be a date in the form YYYY-MM-DD"]) from None


def _save(project: Path, name: str, value: str | None) -> Path:
    path = project / FILE_NAME
    try:
        record = _read(project)
    except (SpecError, ValueError):
        record = {}
    record[name] = value
    record = {key: item for key, item in record.items() if item is not None}
    if record:
        path.write_text(json.dumps(record) + "\n", encoding="utf-8")
    else:
        path.unlink(missing_ok=True)
    return path


def save_status(project: Path, status: str) -> Path:
    return _save(project, "status", status)


def save_publish_on(project: Path, day: date | None) -> Path:
    return _save(project, PUBLISH_ON, day.isoformat() if day else None)
