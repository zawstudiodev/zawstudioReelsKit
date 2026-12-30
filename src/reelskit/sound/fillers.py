"""Finds filler words and repeated takes in the words of a recording. It only marks them."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher

from reelskit.sound.words import SpokenWord
from reelskit.standards import MIN_TAKE_WORDS, TAKE_PAUSE_S, TAKE_SIMILARITY, TAKE_WINDOW_S

FILLER = "filler"
REPEATED_TAKE = "repeated take"
REASONS = (FILLER, REPEATED_TAKE)
FILLERS = {
    "en": ("um", "uh", "uhm", "erm", "er", "hmm", "mm"),
    "pl": ("yyy", "eee", "mmm", "hmm", "yhm", "ym"),
}
_ENDS = (".", "?", "!", "\u2026")


@dataclass(frozen=True, slots=True)
class Found:
    start: float
    end: float
    reason: str
    text: str


def _plain(word: str) -> str:
    return re.sub(r"[^\w\s'-]", "", word.casefold()).strip("'-")


def _sound(word: str) -> str:
    """Write a drawn out word as a short one, so that ``ummm`` is ``um``. A single letter is never a filler."""
    plain = _plain(word)
    return re.sub(r"([^\W\d_])\1+", r"\1", plain) if len(plain) > 1 else f"={plain}"


def _fillers(words: Sequence[SpokenWord], listed: Iterable[str]) -> list[tuple[int, int]]:
    phrases = sorted({tuple(map(_sound, entry.split())) for entry in listed if entry.split()}, key=len, reverse=True)
    heard = [_sound(word.text) for word in words]
    found: list[tuple[int, int]] = []
    first = 0
    while first < len(words):
        length = next((len(phrase) for phrase in phrases if tuple(heard[first : first + len(phrase)]) == phrase), 0)
        if length:
            found.append((first, first + length))
        first += length or 1
    return found


def _sentences(words: Sequence[SpokenWord]) -> list[list[SpokenWord]]:
    sentences: list[list[SpokenWord]] = []
    for word in words:
        last = sentences[-1][-1] if sentences else None
        if last is None or last.text.endswith(_ENDS) or word.start - last.end >= TAKE_PAUSE_S:
            sentences.append([])
        sentences[-1].append(word)
    return sentences


def _alike(earlier: list[str], later: list[str]) -> bool:
    """Tell if the later sentence says the earlier one again, whole or as the start of a longer one."""
    if min(len(earlier), len(later)) < MIN_TAKE_WORDS:
        return False
    again = later[: len(earlier)]
    return any(SequenceMatcher(None, earlier, other).ratio() >= TAKE_SIMILARITY for other in (later, again))


def find(words: Sequence[SpokenWord], listed: Iterable[str]) -> list[Found]:
    """Return every filler word and every take that is said again soon after, in the order of speech."""
    spans = _fillers(words, listed)
    found = [
        Found(words[first].start, words[after - 1].end, FILLER, " ".join(word.text for word in words[first:after]))
        for first, after in spans
    ]
    skipped = {number for first, after in spans for number in range(first, after)}
    sentences = _sentences([word for number, word in enumerate(words) if number not in skipped])
    said = [[_plain(word.text) for word in sentence] for sentence in sentences]
    for number, sentence in enumerate(sentences):
        for later in range(number + 1, len(sentences)):
            if sentences[later][0].start - sentence[-1].end > TAKE_WINDOW_S:
                break
            if _alike(said[number], said[later]):
                text = " ".join(word.text for word in sentence)
                found.append(Found(sentence[0].start, sentence[-1].end, REPEATED_TAKE, text))
                break
    return sorted(found, key=lambda one: one.start)
