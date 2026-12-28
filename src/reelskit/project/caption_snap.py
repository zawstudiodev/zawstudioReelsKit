"""Moves the moment at which one caption replaces another to a pause of the voice."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from reelskit.delivery import settings
from reelskit.film.spec import Audio
from reelskit.schema import build, read_object
from reelskit.sound import pauses
from reelskit.sound.levels import silences
from reelskit.standards import CAPTION_PAUSE_S, MIN_CAPTION_PART_S

TIME_DIGITS = 3
VOICE_FIELDS = ("voice", "audio")

type Values = dict[str, Any]
type Span = tuple[float, float]


@dataclass(frozen=True, slots=True)
class Snapped:
    """The captions after the change. ``blocked`` holds the place of every break that stays and the reason."""

    captions: list[Values]
    moved: int
    kept: int
    blocked: list[tuple[int, str]]


def film_voice(project_dir: Path) -> Audio | None:
    """Return the sound of the film that holds the voice, or None when the film names none."""
    path = settings.engine_file(project_dir)
    spec = read_object(path) if path else {}
    for field in VOICE_FIELDS:
        if value := spec.get(field):
            values = {"file": value} if isinstance(value, str) else value
            return build(Audio, values, f"{path.name if path else ''}: {field}")
    return None


def film_pauses(recording: Path, start_s: float, length: float) -> tuple[Span, ...]:
    """Return the pauses of a recording in seconds of the film, which starts at second ``start_s`` of it."""
    levels = pauses.measure(recording, start_s + length)
    limit = pauses.find_limit(levels.peaks, CAPTION_PAUSE_S)
    if limit is None:
        raise ValueError(f"{recording.name} holds only silence, so it has no pauses between words")
    found = (
        (place.start - start_s, place.end - start_s) for place in silences(levels, limit, shortest=CAPTION_PAUSE_S)
    )
    return tuple((round(max(start, 0), TIME_DIGITS), round(end, TIME_DIGITS)) for start, end in found if end > 0)


def _obstacle(earlier: Values, later: Values, end: float, moment: float) -> str:
    """Say why the break cannot be at ``moment``, when the earlier caption would then end at ``end``."""
    for old, new in ((earlier, end - earlier["start"]), (later, later["end"] - moment)):
        if new < min(MIN_CAPTION_PART_S, old["end"] - old["start"]) - 10**-TIME_DIGITS:
            return f"a caption would be shorter than {MIN_CAPTION_PART_S:g} s"
    before, after = earlier.get("words", []), later.get("words", [])
    if any(max(word["start"] + 10**-TIME_DIGITS, word.get("end", 0)) > end for word in before):
        return "it would cut a word"
    if any(word["start"] < moment for word in after):
        return "it would cut a word"
    return ""


def snap(captions: Sequence[Values], found: Sequence[Span], limit: float, gap: float) -> Snapped:
    """Move every break to the nearest pause that is at most ``limit`` seconds away.

    Captions that are at most ``gap`` seconds apart stay together. No caption gets shorter than the minimum time.
    """
    result = [dict(caption) for caption in captions]
    moved = kept = 0
    blocked: list[tuple[int, str]] = []
    for place in range(1, len(result)):
        earlier, later = result[place - 1], result[place]
        moment = later["start"]
        if any(start <= moment <= end for start, end in found):
            kept += 1
            continue
        targets = sorted(
            (abs(target - moment), target)
            for target in (round(min(max(moment, start), end), TIME_DIGITS) for start, end in found)
            if abs(target - moment) <= limit + 10**-TIME_DIGITS
        )
        reason = f"no pause within {limit:g} s"
        touching = moment - earlier["end"] <= gap
        for _, target in targets:
            end = target if touching else min(earlier["end"], target)
            reason = _obstacle(earlier, later, end, target)
            if not reason:
                result[place - 1] = earlier | {"end": end}
                result[place] = later | {"start": target}
                moved += 1
                break
        if reason:
            blocked.append((place, reason))
    return Snapped(result, moved, kept, blocked)
