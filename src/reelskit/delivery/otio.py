"""Timeline of a video editor as an OpenTimelineIO file.

The fields and the versions of the schemas come from
https://opentimelineio.readthedocs.io/en/latest/tutorials/otio-serialized-schema.html (checked 2026-12-26). The names
of the media files are relative to the timeline file.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

ENDING = ".otio"
VIDEO, AUDIO = "Video", "Audio"
MEDIA_KEY = "DEFAULT_MEDIA"


@dataclass(frozen=True, slots=True)
class Clip:
    """Part of a media file on a track, counted in frames.

    ``at`` is its first frame in the film, ``source`` its first frame in the file and ``available`` the length of the
    file.
    """

    name: str
    file: str
    at: int
    frames: int
    available: int
    source: int = 0


@dataclass(frozen=True, slots=True)
class Track:
    """Clips that do not overlap, in the order of their time."""

    name: str
    clips: tuple[Clip, ...]
    kind: str = VIDEO


@dataclass(frozen=True, slots=True)
class Marker:
    name: str
    frame: int
    color: str = "GREEN"


@dataclass(frozen=True, slots=True)
class EditTimeline:
    """Film for a video editor. The first track lies at the bottom."""

    name: str
    fps: int
    tracks: tuple[Track, ...]
    markers: tuple[Marker, ...] = ()


def _time(frames: int, fps: int) -> dict[str, object]:
    return {"OTIO_SCHEMA": "RationalTime.1", "rate": float(fps), "value": float(frames)}


def _range(first: int, frames: int, fps: int) -> dict[str, object]:
    return {"OTIO_SCHEMA": "TimeRange.1", "start_time": _time(first, fps), "duration": _time(frames, fps)}


def _item(schema: str, name: str, source_range: dict[str, object] | None) -> dict[str, object]:
    """Return the fields that everything on a timeline has."""
    lists: dict[str, object] = {"effects": [], "markers": []}
    return {"OTIO_SCHEMA": schema, "metadata": {}, "name": name, "source_range": source_range, **lists, "enabled": True}


def _clip(clip: Clip, fps: int) -> dict[str, object]:
    media = {
        "OTIO_SCHEMA": "ExternalReference.1",
        "metadata": {},
        "name": clip.file,
        "available_range": _range(0, clip.available, fps),
        "available_image_bounds": None,
        "target_url": quote(clip.file),
    }
    item = _item("Clip.2", clip.name, _range(clip.source, clip.frames, fps))
    return item | {"media_references": {MEDIA_KEY: media}, "active_media_reference_key": MEDIA_KEY}


def _track(track: Track, fps: int) -> dict[str, object]:
    children: list[dict[str, object]] = []
    end = 0
    for clip in track.clips:
        if clip.at > end:
            children.append(_item("Gap.1", "", _range(0, clip.at - end, fps)))
        children.append(_clip(clip, fps))
        end = clip.at + clip.frames
    return _item("Track.1", track.name, None) | {"children": children, "kind": track.kind}


def _marker(marker: Marker, fps: int) -> dict[str, object]:
    place = _range(marker.frame, 1, fps)
    return {
        "OTIO_SCHEMA": "Marker.2",
        "metadata": {},
        "name": marker.name,
        "color": marker.color,
        "marked_range": place,
    }


def document(timeline: EditTimeline) -> dict[str, object]:
    fps = timeline.fps
    stack = _item("Stack.1", "tracks", None)
    stack["markers"] = [_marker(marker, fps) for marker in timeline.markers]
    stack["children"] = [_track(track, fps) for track in timeline.tracks]
    return {
        "OTIO_SCHEMA": "Timeline.1",
        "metadata": {},
        "name": timeline.name,
        "global_start_time": None,
        "tracks": stack,
    }


def save(timeline: EditTimeline, folder: Path) -> Path:
    file = folder / f"{timeline.name}{ENDING}"
    file.write_text(json.dumps(document(timeline), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return file


def lanes(clips: Sequence[Clip]) -> list[tuple[Clip, ...]]:
    """Spread clips over tracks, so that none overlaps and a later one stays above every earlier one that it meets."""
    levels: list[int] = []
    for index, clip in enumerate(clips):
        below = (
            level
            for other, level in zip(clips[:index], levels, strict=True)
            if other.at < clip.at + clip.frames and clip.at < other.at + other.frames
        )
        levels.append(max(below, default=-1) + 1)
    chosen = [
        [clip for clip, level in zip(clips, levels, strict=True) if level == lane]
        for lane in range(max(levels, default=-1) + 1)
    ]
    return [tuple(sorted(lane, key=lambda clip: clip.at)) for lane in chosen]
