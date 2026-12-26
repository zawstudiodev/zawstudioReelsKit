"""Sounds that a film page asks for with ``cue()``. This module needs no extra package, ``effects`` plays them."""

from __future__ import annotations

import warnings
from collections.abc import Callable, Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Cue:
    """A sound by its name and its second of the film. ``strength`` is above 0 and at most 1, the full volume."""

    at: float
    sound: str
    strength: float = 1


class CueWarning(UserWarning):
    """A cue that nobody will hear, or only a part of it. The film is made anyway."""


def warn(message: str) -> None:
    warnings.warn(message, CueWarning, stacklevel=2)


def moments(cues: Sequence[Cue]) -> str:
    return ", ".join(f"{round(cue.at, 3):g} s" for cue in cues)


def warn_about_late(cues: Sequence[Cue], duration: float, lead: Callable[[str], float]) -> None:
    """Warn about cues after the film. ``lead`` tells how long a sound is heard before its cue, so it can end there."""
    for cue in cues:
        begun = cue.at - lead(cue.sound) < duration
        if cue.at > duration or not begun:
            late = f"the cue '{cue.sound}' at {moments([cue])} comes after the end of the film ({duration:g} s)"
            warn(f"{late}, only the start of its sound is heard" if begun else late)
