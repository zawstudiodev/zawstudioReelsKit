"""Finds when each word of a script is spoken. The words keep the spelling of the script."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from itertools import groupby

from reelskit.sound.words import SpokenWord, in_order

STRESS_MARKS = frozenset("ˈˌ")


@dataclass(frozen=True, slots=True)
class Sound:
    """One letter or phoneme with its time."""

    sign: str
    start: float
    end: float


def script_words(text: str) -> list[str]:
    """Split a text at its spaces. A lone mark such as a dash belongs to the word before it."""
    words: list[str] = []
    for part in text.split():
        if words and not any(map(str.isalnum, part)):
            words[-1] += f" {part}"
        else:
            words.append(part)
    return words


def letters(words: Iterable[SpokenWord]) -> list[Sound]:
    """Divide the time of every heard word equally between its letters."""
    sounds: list[Sound] = []
    for word in words:
        signs = [sign for sign in word.text.lower() if sign.isalnum()]
        step = (word.end - word.start) / len(signs) if signs else 0.0
        sounds += (
            Sound(sign, word.start + index * step, word.start + (index + 1) * step) for index, sign in enumerate(signs)
        )
    return sounds


def _is_spoken(sign: str) -> bool:
    return sign.isalnum() and sign not in STRESS_MARKS


def _matched(spelled: Sequence[str], sounds: Sequence[Sound]) -> list[tuple[float, float] | None]:
    """Compare the signs of all words with the sounds and return the time of every word that was found."""
    signs = [(sign, index) for index, word in enumerate(spelled) for sign in word.lower() if _is_spoken(sign)]
    heard = [sound for sound in sounds if _is_spoken(sound.sign)]
    texts = ("".join(sign for sign, _ in signs), "".join(sound.sign for sound in heard))
    times: list[tuple[float, float] | None] = [None] * len(spelled)
    for first, second, size in SequenceMatcher(None, *texts, autojunk=False).get_matching_blocks():
        for (_, index), sound in zip(signs[first : first + size], heard[second : second + size], strict=True):
            start, end = times[index] or (sound.start, sound.end)
            times[index] = (min(start, sound.start), max(end, sound.end))
    return times


def follow(words: Sequence[str], spelled: Sequence[str], sounds: Sequence[Sound]) -> list[SpokenWord]:
    """Give every word of the script the time of its sounds.

    ``spelled`` holds each word in the signs of ``sounds``. Words that were not found share the time between their
    neighbors.
    """
    if not sounds:
        return []
    times, found, previous = _matched(spelled, sounds), list[SpokenWord](), sounds[0].start
    for is_missing, group in groupby(enumerate(times), key=lambda item: item[1] is None):
        indexes = [index for index, _ in group]
        if not is_missing:
            found += (SpokenWord(words[index], *time) for index in indexes if (time := times[index]))
            previous = found[-1].end
            continue
        following = next((time[0] for time in times[indexes[-1] + 1 :] if time), sounds[-1].end)
        step = max(following - previous, 0.0) / len(indexes)
        found += (
            SpokenWord(words[index], previous + place * step, previous + (place + 1) * step)
            for place, index in enumerate(indexes)
        )
    return in_order(found)
