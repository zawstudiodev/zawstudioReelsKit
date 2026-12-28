"""Warns about licenses that end, from the ``expires`` date that a person adds to an entry of a manifest."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta
from pathlib import Path

from reelskit.project.assets import AssetRecord, find_record, load_manifest
from reelskit.project.used_assets import used_assets
from reelskit.schema import SpecError
from reelskit.standards import LICENSE_EXPIRY_WARNING_DAYS


def note(file: str, record: AssetRecord, today: date) -> str | None:
    """Return the warning for one file, or nothing when its license has no end or the end is far away."""
    value = record.extra.get("expires")
    if value is None or value == "":
        return None
    try:
        expires = date.fromisoformat(value)
    except (TypeError, ValueError):
        return f"{file}: expires must be a date such as 2027-01-31, not '{value}'"
    if expires < today:
        return f"{file}: the license expired on {expires}, renew it before you publish a film with this file"
    if expires - today <= timedelta(days=LICENSE_EXPIRY_WARNING_DAYS):
        return f"{file}: the license expires on {expires}, renew it if you publish this file after that day"
    return None


def film_notes(film: Path, root: Path, today: date) -> list[str]:
    """Return the warnings for the files that a film uses."""
    try:
        found = [find_record(root, file) for file in used_assets(film, root).files]
    except (OSError, ValueError, SpecError) as error:
        return [f"the end of the licenses was not checked: {error}"]
    notes = (
        note((manifest.parent / record.path).as_posix(), record, today) for manifest, record in filter(None, found)
    )
    return [text for text in notes if text]


def folder_notes(root: Path, folders: Iterable[str], today: date) -> list[str]:
    """Return the warnings for every entry of the manifests in these folders, as paths from the root."""
    notes: list[str | None] = []
    for folder in folders:
        try:
            records = load_manifest(root / folder)
        except (OSError, ValueError, SpecError) as error:
            notes.append(f"the end of the licenses was not checked: {error}")
            continue
        notes += [note(f"{folder}/{record.path}", record, today) for record in records]
    return [text for text in notes if text]
