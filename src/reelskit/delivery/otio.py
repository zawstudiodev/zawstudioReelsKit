"""Writes an OpenTimelineIO file as plain JSON, so it needs no package. All places are whole frames."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class Media:
    """File next to the timeline that plays from its start for so many frames."""

    name: str
    frames: int


@dataclass(frozen=True, slots=True)
class Note:
    """Marker on a track of its own, from one frame of the film."""

    name: str
    start: int
    frames: int = 1


def _time(value: int, rate: float) -> dict[str, Any]:
    return {"OTIO_SCHEMA": "RationalTime.1", "value": value, "rate": rate}


def _range(start: int, frames: int, rate: float) -> dict[str, Any]:
    return {"OTIO_SCHEMA": "TimeRange.1", "start_time": _time(start, rate), "duration": _time(frames, rate)}


def _clip(media: Media, rate: float) -> dict[str, Any]:
    whole = _range(0, media.frames, rate)
    reference = {"OTIO_SCHEMA": "ExternalReference.1", "target_url": media.name, "available_range": whole}
    return {"OTIO_SCHEMA": "Clip.1", "name": media.name, "source_range": whole, "media_reference": reference}


def _track(name: str, kind: str, children: Sequence[dict[str, Any]]) -> dict[str, Any]:
    return {"OTIO_SCHEMA": "Track.1", "name": name, "kind": kind, "children": list(children)}


def _notes(name: str, notes: Sequence[Note], frames: int, rate: float) -> dict[str, Any]:
    """Return a track that is empty for the whole film and carries only markers."""
    markers = [
        {"OTIO_SCHEMA": "Marker.2", "name": note.name, "marked_range": _range(note.start, note.frames, rate)}
        for note in notes
    ]
    gap = {"OTIO_SCHEMA": "Gap.1", "name": "", "source_range": _range(0, frames, rate), "markers": markers}
    return _track(name, "Video", [gap])


def timeline(
    name: str,
    rate: float,
    scenes: Sequence[Media],
    sounds: Sequence[tuple[str, Media]],
    notes: Sequence[tuple[str, Sequence[Note]]],
) -> str:
    """Return the timeline: the scenes in a row, one audio track for each sound and one track for each kind of note.

    A kind of note without any note gets no track.
    """
    frames = sum(scene.frames for scene in scenes)
    tracks = [_track("Scenes", "Video", [_clip(scene, rate) for scene in scenes])]
    tracks += [_notes(track, found, frames, rate) for track, found in notes if found]
    tracks += [_track(track, "Audio", [_clip(sound, rate)]) for track, sound in sounds]
    content = {
        "OTIO_SCHEMA": "Timeline.1",
        "name": name,
        "global_start_time": _time(0, rate),
        "tracks": {"OTIO_SCHEMA": "Stack.1", "name": "tracks", "children": tracks},
    }
    return json.dumps(content, ensure_ascii=False, indent=2) + "\n"
