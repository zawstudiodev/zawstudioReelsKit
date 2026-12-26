"""Captions that describe sounds for viewers who cannot hear them: their import, their places and their absence."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from itertools import batched

from reelskit.project.caption_marks import is_sound
from reelskit.project.captions import SOUND, Caption
from reelskit.sound.levels import Hit, Levels, silences

SHORTEST_S = 1.0
MUSIC_S = 3.0
HIT_S = 1.5
REST_S = 1.0
MUSIC, NO_DESCRIPTION = "[music]", "[...]"

type Span = tuple[float, float]


@dataclass(frozen=True, slots=True)
class Proposal:
    """A caption that somebody has to describe, and why the film needs one at this moment."""

    caption: Caption
    reason: str


def with_kinds(captions: Iterable[Caption]) -> list[Caption]:
    """Mark the captions that hold only descriptions such as ``[door slams]``."""
    return [replace(caption, kind=SOUND) if is_sound(caption.text) else caption for caption in captions]


def _free(span: Span, captions: Iterable[Caption]) -> Iterator[Span]:
    """Yield the parts of a span without a caption that are long enough to read one."""
    start, end = span
    for caption in sorted(captions, key=lambda caption: caption.start):
        if min(caption.start, end) - start >= SHORTEST_S:
            yield start, min(caption.start, end)
        start = max(start, caption.end)
    if end - start >= SHORTEST_S:
        yield start, end


def _sounding(levels: Levels, duration: float) -> list[Span]:
    edges = [0.0, *(edge for place in silences(levels) for edge in (place.start, place.end)), duration]
    return [(start, end) for start, end in batched(edges, 2, strict=True) if end > start]


def _proposal(free: Span, length: float, text: str, reason: str) -> Proposal:
    start, end = free
    return Proposal(Caption(start, round(min(end, start + length), 3), text, kind=SOUND), reason)


def _is_described(span: Span, captions: Iterable[Caption]) -> bool:
    start, end = span
    return any(caption.kind == SOUND and caption.start < end and caption.end > start for caption in captions)


def _long_sounds(levels: Levels, duration: float, captions: list[Caption], *, plays_music: bool) -> Iterator[Proposal]:
    """Yield the first free moment of every part with sound, because music needs a description only when it begins."""
    for start, end in _sounding(levels, duration):
        text = MUSIC if plays_music and end - start >= MUSIC_S else NO_DESCRIPTION
        free = next(_free((start, end), captions), None)
        if free and not _is_described((start, free[0]), captions):
            yield _proposal(free, MUSIC_S, text, "sound without a caption")


def _single_hits(hits: Iterable[Hit], duration: float, captions: list[Caption]) -> Iterator[Proposal]:
    """Yield the hits far from others. Hits close to each other are the rhythm of music or the syllables of speech."""
    times = [hit.time for hit in hits]
    for time in times:
        free = next(_free((time, duration), captions), None)
        if free and free[0] == time and not any(0 < abs(time - other) < REST_S for other in times):
            yield _proposal(free, HIT_S, NO_DESCRIPTION, "a single hit")


def propose(
    levels: Levels, hits: Iterable[Hit], duration: float, captions: list[Caption], *, plays_music: bool
) -> list[Proposal]:
    """Find the sounds that no caption describes. Nobody listens here, so a person has to say what they are."""
    found = list(_long_sounds(levels, duration, captions, plays_music=plays_music))
    taken = captions + [proposal.caption for proposal in found]
    found += _single_hits(hits, duration, taken)
    return sorted(found, key=lambda proposal: proposal.caption.start)
