"""The status that the owner gives a project, saved in ``status.json``. It publishes nothing."""

from __future__ import annotations

import json
from pathlib import Path

from reelskit.schema import SpecError, read_object

OWNER_STATUSES = ("draft", "review", "approved", "published")
FILE_NAME = "status.json"


def read_status(project: Path) -> str | None:
    path = project / FILE_NAME
    if not path.exists():
        return None
    status = read_object(path).get("status")
    if status not in OWNER_STATUSES:
        raise SpecError([f"{FILE_NAME}: status must be one of {', '.join(OWNER_STATUSES)}"])
    return str(status)


def save_status(project: Path, status: str) -> Path:
    path = project / FILE_NAME
    path.write_text(json.dumps({"status": status}) + "\n", encoding="utf-8")
    return path
