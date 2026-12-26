"""Takes chosen moments out of a finished sound with a filter of ffmpeg, in silence or with a short tone."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from itertools import batched

from reelskit.standards import BLEEP_BELOW_TARGET_DB, BLEEP_HZ, MASK_FADE_S, MASK_MARGIN_S

FRAME_SAMPLES = 480
EARLY_S = 0.02
MOMENTS_PER_FILTER = 8
STEREO = "aformat=channel_layouts=stereo"

type Time = tuple[float, float]


def closed(times: Iterable[Time]) -> list[Time]:
    """Return the times with a margin on both sides, because the times of words are never exact, and join close ones."""
    joined: list[Time] = []
    for start, end in sorted((start - MASK_MARGIN_S, end + MASK_MARGIN_S) for start, end in times if start < end):
        if joined and start - joined[-1][1] <= 2 * MASK_FADE_S:
            joined[-1] = (joined[-1][0], max(end, joined[-1][1]))
        else:
            joined.append((start, end))
    return joined


def bleep_level(lufs: float) -> float:
    """Return the height of a tone that is quieter than a film with this loudness, so it hurts nobody."""
    return float(10 ** ((lufs - BLEEP_BELOW_TARGET_DB) / 20))


def _filter(spans: Sequence[Time], level: float) -> str:
    edges = [(start - MASK_FADE_S, end + MASK_FADE_S) for start, end in spans]
    hidden = "+".join(f"clip(min(t-{start:.3f},{end:.3f}-t)/{MASK_FADE_S:g},0,1)" for start, end in edges)
    active = "+".join(f"between(t,{start - EARLY_S:.3f},{end:.3f})" for start, end in edges)
    tone = f"+{level:.5f}*sin(2*PI*{BLEEP_HZ}*t)*ld(0)" if level else ""
    return f"aeval=exprs='st(0,{hidden});val(ch)*(1-ld(0)){tone}':c=same:enable='{active}'"


def without(times: Iterable[Time], level: float = 0) -> str:
    """Return the filters, or an empty text when there is nothing to take out. A level of 0 leaves silence.

    The sound fades before and after a moment. ffmpeg switches a filter only with whole frames, so the frames are short
    and a filter starts a little early. One filter for many moments would check all of them for every sample, which
    takes minutes. ``aeval`` fails when a step next to it wants other channels, so both of its sides are fixed.
    """
    filters = [_filter(spans, level) for spans in batched(closed(times), MOMENTS_PER_FILTER, strict=False)]
    return ",".join([STEREO, f"asetnsamples=n={FRAME_SAMPLES}:p=0", *filters, STEREO]) if filters else ""
