"""Hides the words of ``data/mask.json`` in captions and finds the moments at which they are spoken."""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import NamedTuple

from reelskit.project import captions
from reelskit.project.captions import Caption, clock
from reelskit.schema import SpecError, read_object
from reelskit.standards import MASK_BLEEP_HZ, MASK_BLEEP_LEVEL, MASK_FADE_S, MASK_PAD_S

FILE_NAME = "mask.json"
CAPTION_STYLES = ("stars", "first-letter")
SOUND_STYLES = ("mute", "bleep")
_TOKEN = re.compile(r"\w+")


class Moment(NamedTuple):
    """When a hidden word is heard. Without ``exact`` times it covers more than the word."""

    start: float
    end: float
    words: str
    exact: bool


@dataclass(frozen=True, slots=True)
class Mask:
    phrases: tuple[tuple[str, ...], ...]
    style: str = CAPTION_STYLES[0]
    sound: str = SOUND_STYLES[0]
    moments: tuple[Moment, ...] = ()


def _tokens(text: str) -> list[str]:
    return _TOKEN.findall(text.casefold())


def _matches(tokens: Sequence[str], phrases: tuple[tuple[str, ...], ...]) -> Iterator[tuple[int, int]]:
    for phrase in phrases:
        size = len(phrase)
        for first in range(len(tokens) - size + 1):
            if tuple(tokens[first : first + size]) == phrase:
                yield first, first + size


def hidden(text: str, mask: Mask) -> str:
    found = list(_TOKEN.finditer(text))
    letters = list(text)
    for first, after in _matches([item[0].casefold() for item in found], mask.phrases):
        for item in found[first:after]:
            kept = 1 if mask.style == "first-letter" else 0
            start, end = item.span()
            letters[start + kept : end] = "*" * (end - start - kept)
    return "".join(letters)


def apply(caption: Caption, mask: Mask) -> Caption:
    words = tuple(replace(word, text=hidden(word.text, mask)) for word in caption.words)
    return replace(caption, text=hidden(caption.text, mask), words=words)


def _timed_tokens(caption: Caption) -> list[tuple[str, float, float, bool]] | None:
    """Return each token with the times of its word, or None when the words are not those of the text."""
    found: list[tuple[str, float, float, bool]] = []
    for index, word in enumerate(caption.words):
        following = caption.words[index + 1].start if index + 1 < len(caption.words) else caption.end
        end = following if word.end is None else word.end
        found += [(token, word.start, end, word.end is not None) for token in _tokens(word.text)]
    return found if [item[0] for item in found] == _tokens(caption.text) else None


def moments(items: Sequence[Caption], mask: Mask) -> Iterator[Moment]:
    for caption in items:
        timed = _timed_tokens(caption) if caption.words else None
        tokens = _tokens(caption.text)
        for first, after in sorted(_matches(tokens, mask.phrases)):
            words = " ".join(tokens[first:after])
            if timed is None:
                yield Moment(caption.start, caption.end, words, False)
            else:
                part = timed[first:after]
                yield Moment(part[0][1], part[-1][2], words, all(item[3] for item in part))


def _rules(path: Path) -> Mask:
    data = read_object(path)
    words = data.get("words")
    problems: list[str] = []
    if not isinstance(words, list) or not words or not all(isinstance(item, str) and _tokens(item) for item in words):
        problems.append(f'{path.name}: "words" must be a list of words or phrases')
    style, sound = data.get("captions", CAPTION_STYLES[0]), data.get("sound", SOUND_STYLES[0])
    if style not in CAPTION_STYLES:
        problems.append(f'{path.name}: "captions" must be {" or ".join(CAPTION_STYLES)}')
    if sound not in SOUND_STYLES:
        problems.append(f'{path.name}: "sound" must be {" or ".join(SOUND_STYLES)}')
    if problems or not isinstance(words, list):
        raise SpecError(problems)
    return Mask(tuple(tuple(_tokens(item)) for item in words), str(style), str(sound))


def load(data: Path, spoken: Path | None = None) -> Mask | None:
    """Read the mask of a project, with the moments of the words in the captions file ``spoken``."""
    path = data / FILE_NAME
    if not path.is_file():
        return None
    mask = _rules(path)
    if spoken is None or not spoken.is_file():
        return mask
    items = list(map(captions.unmarked, captions.load(spoken)))
    return replace(mask, moments=tuple(moments(items, mask)))


def captions_of(file: Path, data: Path) -> list[Caption]:
    """Return the captions of a file as they may be shown: without the hidden words."""
    items, mask = captions.load(file), load(data)
    return items if mask is None else [apply(captions.unmarked(item), mask) for item in items]


def sound_filters(mask: Mask) -> str:
    """Return the ffmpeg filters that mute or bleep the moments, with a short fade around each mute."""
    if not mask.moments:
        return ""
    spans = [(max(0.0, item.start - MASK_PAD_S), item.end + MASK_PAD_S) for item in mask.moments]
    gain = "*".join(f"clip(max(({a:.3f}-t)/{MASK_FADE_S},(t-{b:.3f})/{MASK_FADE_S}),0,1)" for a, b in spans)
    filters = f"asetnsamples=n=240,volume='{gain}':eval=frame"
    if mask.sound == "bleep":
        inside = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in spans)
        tone = f"{MASK_BLEEP_LEVEL}*sin(2*PI*{MASK_BLEEP_HZ}*t)*gt({inside},0)"
        filters += f",aeval='val(ch)+{tone}':c=same"
    return filters


def listed(mask: Mask) -> list[str]:
    exact = {True: "word times", False: "no exact time, so more than the word is covered"}
    return [f"{clock(item.start)} to {clock(item.end)} '{item.words}' ({exact[item.exact]})" for item in mask.moments]


def notes(mask: Mask, texts: Sequence[str]) -> list[str]:
    """Return what the mask cannot cover or cannot time. ``texts`` are the other texts on the screen."""
    found: list[str] = []
    if inexact := [item for item in mask.moments if not item.exact]:
        places = ", ".join(clock(item.start) for item in inexact)
        found.append(f"mask.json: no exact time of a hidden word at {places}, so the sound of a longer part is covered")
    heard = {item.words for item in mask.moments}
    if missing := [" ".join(phrase) for phrase in mask.phrases if " ".join(phrase) not in heard]:
        found.append(f"mask.json: not found in the captions, so their sound stays: {', '.join(missing)}")
    if any(next(_matches(_tokens(text), mask.phrases), None) for text in texts):
        found.append("mask.json: a text of a scene holds a hidden word, and only captions are masked")
    return found
