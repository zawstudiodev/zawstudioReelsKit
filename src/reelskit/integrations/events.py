from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

KNOWN_EVENTS = frozenset(
    {
        "project_created",
        "check_passed",
        "check_failed",
        "render_started",
        "render_finished",
        "loudness_measured",
        "webhook_received",
        "publish_requested",
    }
)
SENSITIVE_PARTS = ("mail", "phone", "token", "password", "secret", "address")
SENSITIVE_WORDS = frozenset({"ip", "ipv4", "ipv6"})
_PROPERTY_KEY = re.compile(r"^[a-z][a-z0-9_]*$")


def _is_sensitive(key: str) -> bool:
    return not SENSITIVE_WORDS.isdisjoint(key.split("_")) or any(part in key for part in SENSITIVE_PARTS)


@dataclass(frozen=True, slots=True)
class Event:
    """Analytics event that rejects property keys likely to hold personal data or secrets."""

    name: str
    project: str
    properties: Mapping[str, str | int | float | bool] = field(default_factory=dict)
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        if self.name not in KNOWN_EVENTS:
            raise ValueError(f"unknown event: {self.name}. Add it to KNOWN_EVENTS and to the documentation.")
        for key, value in self.properties.items():
            if not _PROPERTY_KEY.match(key):
                raise ValueError(f"invalid property key: {key}")
            if _is_sensitive(key):
                raise ValueError(f"property '{key}' may hold sensitive data and is not allowed")
            if not isinstance(value, (str, int, float, bool)):
                raise ValueError(f"property '{key}' must be text, a number or a boolean")
        if self.occurred_at.tzinfo is None:
            raise ValueError("the event time needs a time zone")

    def to_record(self) -> dict[str, Any]:
        return {
            "event": self.name,
            "project": self.project,
            "occurred_at": self.occurred_at.astimezone(UTC).isoformat(timespec="seconds"),
            "properties": dict(self.properties),
        }


class EventLog:
    """Append-only JSON Lines log kept on the local disk."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def append(self, event: Event) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event.to_record(), ensure_ascii=False, sort_keys=True) + "\n")

    def read(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]
