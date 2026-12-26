"""Reads every text that the page of an animated film shows."""

from __future__ import annotations

import math
import re
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import pairwise

from reelskit.motion.camera import Camera
from reelskit.motion.safe_area import SCRIPT
from reelskit.motion.spec import MotionSpec
from reelskit.standards import VISIBLE_OPACITY

STEP_S = 0.25
_END = re.compile(r"\W+$")


@dataclass(frozen=True, slots=True)
class PageText:
    start_s: float
    text: str


@dataclass(frozen=True, slots=True)
class PageTexts:
    """``unread`` means that the page also has a part that the script cannot read."""

    texts: tuple[PageText, ...]
    unread: bool


def _whole(first_seen: dict[str, float]) -> Iterable[str]:
    """Leave out texts that are the start of another one, because an animation writes them letter by letter."""
    ordered = sorted((_END.sub("", text), text) for text in first_seen)
    starts = {text for (start, text), (following, _) in pairwise(ordered) if following.startswith(start)}
    return (text for text in first_seen if text not in starts)


def read_texts(spec: MotionSpec, camera: Camera) -> PageTexts:
    """Read the visible texts four times in each second, so that a text for one spoken word is not missed."""
    script = SCRIPT.read_text(encoding="utf-8")
    first_seen: dict[str, float] = {}
    unread = False
    for step in range(math.ceil(spec.duration / STEP_S)):
        time = step * STEP_S
        answer = camera.ask(time, script, VISIBLE_OPACITY)
        unread = unread or answer["unread"]
        for box in answer["boxes"]:
            first_seen.setdefault(box["text"], time)
    return PageTexts(tuple(PageText(first_seen[text], text) for text in _whole(first_seen)), unread)
