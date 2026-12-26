"""Finds sentences that a person said again shortly after, because the first attempt went wrong."""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Sequence
from difflib import SequenceMatcher
from operator import eq

from reelskit.sound.fillers import plain
from reelskit.sound.words import SpokenWord
from reelskit.standards import MAX_TAKE_GAP_S, MAX_TAKE_S, MIN_TAKE_WORDS, PHRASE_PAUSE_S, SAME_TAKE_SHARE

FIRST_WORDS = 3
CLEAR_WORDS = 5


def _borders(words: Sequence[SpokenWord]) -> list[int]:
    """Return the first word of every phrase and the end of the last one. A phrase ends at a mark or a pause."""
    inner = (
        place
        for place in range(1, len(words))
        if not words[place - 1].text[-1:].isalnum() or words[place].start - words[place - 1].end >= PHRASE_PAUSE_S
    )
    return [0, *inner, len(words)]


def _starts_alike(take: Sequence[str], again: Sequence[str]) -> bool:
    return sum(map(eq, take, again, strict=False)) >= FIRST_WORDS - 1


def _is_repeated(take: Sequence[str], again: Sequence[str]) -> bool:
    """Compare the words of two attempts.

    A person can break off in the last word, so its beginning is enough. After many equal words it can be any word,
    because a model writes half a word as another one.
    """
    if len(take) < MIN_TAKE_WORDS or len(take) != len(again):
        return False
    *said, last = take
    *repeated, whole = again
    same = sum(block.size for block in SequenceMatcher(None, said, repeated, autojunk=False).get_matching_blocks())
    is_end_fine = whole.startswith(last) or same == len(said) >= CLEAR_WORDS
    return (same + is_end_fine) / len(take) >= SAME_TAKE_SHARE


class _Search:
    def __init__(self, words: Sequence[SpokenWord]) -> None:
        self.words = words
        self.spoken = [plain(word.text) for word in words]
        self.borders = _borders(words)

    def _heard(self, first: int, count: int) -> list[str]:
        return self.spoken[first : first + count]

    def _longest(self, number: int, again: int) -> int | None:
        """Return the border after the longest take from phrase ``number`` on that word ``again`` starts anew."""
        first = self.borders[number]
        for end in range(bisect_right(self.borders, again) - 1, number, -1):
            stop = self.borders[end]
            if self.words[again].start - self.words[stop - 1].end > MAX_TAKE_GAP_S:
                return None
            if _is_repeated(self._heard(first, stop - first), self._heard(again, stop - first)):
                return end
        return None

    def _end(self, number: int) -> int | None:
        first = self.borders[number]
        for again in self.borders[number + 1 : -1]:
            if self.words[again].start - self.words[first].start > MAX_TAKE_S:
                return None
            if _starts_alike(self._heard(first, FIRST_WORDS), self._heard(again, FIRST_WORDS)):
                end = self._longest(number, again)
                if end is not None:
                    return end
        return None

    def takes(self) -> list[range]:
        found: list[range] = []
        number = 0
        while number < len(self.borders) - 1:
            end = self._end(number)
            if end is not None:
                found.append(range(self.borders[number], self.borders[end]))
            number = number + 1 if end is None else end
        return found


def find(words: Sequence[SpokenWord]) -> list[range]:
    """Return the places of all attempts at a sentence except the last one, which is the one to keep."""
    return _Search(words).takes() if words else []
