"""Words about captions of an animated film that cover an element with ``data-keep-clear`` in every position."""

from __future__ import annotations

from collections.abc import Callable, Sequence

type BlockedReport = Callable[[Sequence[tuple[float, float]]], None]


def problems(blocked: Sequence[tuple[float, float]]) -> list[str]:
    """Return one message for each part of the film without a free place for the captions."""
    advice = "add a position to `positions` or move an element with data-keep-clear"
    return [f"captions have no free place from {start:g} s to {end:g} s, {advice}" for start, end in blocked]
