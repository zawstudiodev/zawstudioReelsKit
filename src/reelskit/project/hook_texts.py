"""When the first text of a film comes and how small it is, from the film settings or the film page."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from reelskit.film.spec import FilmSpec
from reelskit.motion.render import survey
from reelskit.motion.safe_area import moments_until
from reelskit.motion.spec import MotionSpec
from reelskit.project.captions import Caption
from reelskit.standards import HOOK_S


@dataclass(frozen=True, slots=True)
class Texts:
    """``unread`` means that the film can have text that nothing measured."""

    first_s: float | None
    smallest_px: float | None
    unread: bool = False


def _texts(found: Sequence[tuple[float, float]], unread: bool = False) -> Texts:
    """Take pairs of the time and size of each text."""
    early = [(time, size) for time, size in found if time < HOOK_S]
    if not early:
        return Texts(None, None, unread)
    return Texts(round(min(time for time, _ in early), 2), min(size for _, size in early), unread)


def from_film(spec: FilmSpec, captions: Sequence[Caption]) -> Texts:
    found = [(block.start or 0.0, float(block.size)) for block in spec.blocks.values() if not block.fine_print]
    if spec.captions:
        found += [(item.start, float(spec.captions.size)) for item in captions]
    return _texts(found)


def from_page(spec: MotionSpec, root: Path) -> Texts:
    moments = survey(spec, root, lambda camera: moments_until(spec, camera, min(HOOK_S, spec.duration)))
    found = [(moment.time, box.size or math.inf) for moment in moments for box in moment.boxes if not box.fine]
    unread = not found or any(moment.unread for moment in moments)
    return _texts(found, unread)
