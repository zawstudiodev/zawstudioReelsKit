"""Finds filler words such as "um". They are not silent, so silence detection leaves them in."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Sequence
from itertools import groupby
from types import MappingProxyType
from unicodedata import normalize

from reelskit.sound.words import SpokenWord

WORDS = MappingProxyType(
    {
        "en": ("um", "uh", "uhm", "ah", "er", "erm", "hm"),
        "pl": ("y", "ym", "e", "em", "ehm", "hm"),
    }
)

type Pattern = tuple[re.Pattern[str], ...]


def plain(text: str) -> str:
    """Return a word without its punctuation and capital letters, so that ``U.M.`` and ``um`` are the same."""
    return re.sub(r"[\W_]+", "", normalize("NFC", text).casefold())


def _pattern(word: str) -> re.Pattern[str]:
    """Match a word with longer sounds too, because a model can write ``um`` as ``ummm``."""
    runs = ((letter, len(list(run))) for letter, run in groupby(plain(word)))
    return re.compile("".join(f"{re.escape(letter)}{{{count},}}" for letter, count in runs))


def _length_at(spoken: Sequence[str], place: int, patterns: Iterable[Pattern]) -> int:
    """Return how many words from ``place`` on are a filler."""
    for pattern in patterns:
        heard = spoken[place : place + len(pattern)]
        if len(heard) == len(pattern) and all(map(re.Pattern.fullmatch, pattern, heard, strict=True)):
            return len(pattern)
    return 0


def find(words: Iterable[SpokenWord], fillers: Iterable[str]) -> Iterator[range]:
    """Return the places of filler words. A filler can have several words, the longest one wins."""
    patterns = sorted((tuple(map(_pattern, filler.split())) for filler in fillers), key=len, reverse=True)
    spoken = [plain(word.text) for word in words]
    place = 0
    while place < len(spoken):
        length = _length_at(spoken, place, patterns)
        if length:
            yield range(place, place + length)
        place += max(length, 1)


def as_text(fillers: Sequence[str]) -> str:
    """Return filler words as a sentence for a speech model, which would otherwise leave them out."""
    return f"{', '.join(fillers).capitalize()}." if fillers else ""
