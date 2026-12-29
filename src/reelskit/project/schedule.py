"""Writes the publishing dates of projects as an iCalendar file (RFC 5545). It publishes nothing."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

LINE_OCTETS = 75


@dataclass(frozen=True, slots=True)
class Planned:
    name: str
    day: date
    status: str | None


def _escaped(text: str) -> str:
    for old, new in (("\\", "\\\\"), (";", "\\;"), (",", "\\,"), ("\r", ""), ("\n", "\\n")):
        text = text.replace(old, new)
    return text


def _folded(line: str) -> str:
    """Break a line after at most 75 bytes without cutting a character."""
    parts = [""]
    size = 0
    for character in line:
        width = len(character.encode())
        if size + width > LINE_OCTETS:
            parts.append(" ")
            size = 1
        parts[-1] += character
        size += width
    return "\r\n".join(parts)


def calendar_text(planned: Iterable[Planned], made: datetime) -> str:
    """Return one all-day event for each date. A project keeps its event when its date or status changes."""
    stamp = made.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//ZAWStudio//Reels Kit//EN", "CALSCALE:GREGORIAN"]
    for item in sorted(planned, key=lambda item: (item.day, item.name)):
        status = item.status or "not set"
        lines += [
            "BEGIN:VEVENT",
            f"UID:{_escaped(item.name)}@zawstudio-reels",
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{item.day:%Y%m%d}",
            f"DTEND;VALUE=DATE:{item.day + timedelta(days=1):%Y%m%d}",
            f"SUMMARY:{_escaped(f'{item.name} ({status})')}",
            f"DESCRIPTION:{_escaped(f'Status: {status}')}",
            "TRANSP:TRANSPARENT",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "".join(f"{_folded(line)}\r\n" for line in lines)
