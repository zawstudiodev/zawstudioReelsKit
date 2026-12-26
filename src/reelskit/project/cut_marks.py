"""Marks filler words and repeated takes in a cut list.

A mark is a part of its own with a note that gives the reason. It stays in the clip until a person takes it out.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from textwrap import shorten

from reelskit.project.cut_list import Cut
from reelskit.sound import fillers, takes
from reelskit.sound.words import SpokenWord
from reelskit.standards import MARK_MARGIN_S, MIN_MARKED_PART_S, MIN_SILENCE_S

FILLER = "filler"
TAKE = "repeated take"
TEXT_LENGTH = 80


@dataclass(frozen=True, slots=True)
class Mark:
    """A moment of a recording that probably has to go, in seconds."""

    start: float
    end: float
    reason: str
    text: str

    @property
    def note(self) -> str:
        return f"{self.reason}: {self.text}"


def reason_of(cut: Cut) -> str:
    """Return why a part is marked, or nothing for a part that stays."""
    return next((reason for reason in (FILLER, TAKE) if cut.note.startswith(f"{reason}: ")), "")


def _short(text: str) -> str:
    return shorten(text, TEXT_LENGTH, placeholder=" ...")


def _mark(words: Sequence[SpokenWord], place: range, reason: str) -> Mark:
    """Return the time from just before the first word to just before the next one, so that one of two pauses stays.

    A longer pause after a filler word stays too, because it can show something.
    """
    first, last = words[place.start], words[place[-1]]
    before = words[place.start - 1].end if place.start else 0.0
    start = first.start - min(MARK_MARGIN_S, (first.start - before) / 2)
    end = last.end + MARK_MARGIN_S
    if place.stop < len(words):
        following = words[place.stop].start
        pause = following - last.end
        if reason == TAKE or pause <= MIN_SILENCE_S:
            end = following - min(MARK_MARGIN_S, pause / 2)
    return Mark(start, end, reason, _short(" ".join(words[number].text for number in place)))


def _places(words: Sequence[SpokenWord], filler_words: Iterable[str]) -> Iterator[tuple[range, str]]:
    """Yield what a person would cut. A filler word in a repeated take is not named on its own."""
    found = list(fillers.find(words, filler_words))
    skipped = {number for place in found for number in place}
    clear = [number for number, word in enumerate(words) if number not in skipped and fillers.plain(word.text)]
    attempts = [
        range(clear[take.start], clear[take[-1]] + 1) for take in takes.find([words[number] for number in clear])
    ]
    in_takes = {number for take in attempts for number in take}
    yield from ((take, TAKE) for take in attempts)
    yield from ((place, FILLER) for place in found if place.start not in in_takes)


def find(words: Sequence[SpokenWord], filler_words: Iterable[str]) -> list[Mark]:
    """Return the marks of a recording in their order. Filler words right after each other are one mark."""
    marks: list[Mark] = []
    for place, reason in sorted(_places(words, filler_words), key=lambda item: item[0].start):
        mark = _mark(words, place, reason)
        last = marks[-1] if marks else None
        if last and mark.reason == last.reason == FILLER and mark.start - last.end < MIN_MARKED_PART_S:
            marks[-1] = replace(last, end=mark.end, text=_short(f"{last.text} {mark.text}"))
        else:
            marks.append(mark)
    return marks


def _split(cut: Cut, marks: Iterable[Mark]) -> Iterator[Cut]:
    """Cut a part at its marks. A rest that is too short to see or hear belongs to the mark next to it."""
    place = cut.from_
    for mark in marks:
        start, end = max(mark.start, place), min(mark.end, cut.to)
        if end - start < MIN_MARKED_PART_S:
            continue
        if start - place < MIN_MARKED_PART_S:
            start = place
        else:
            yield replace(cut, from_=place, to=start)
        if cut.to - end < MIN_MARKED_PART_S:
            end = cut.to
        yield replace(cut, from_=start, to=end, note=mark.note)
        place = end
    if place < cut.to:
        yield replace(cut, from_=place)


def _touch(earlier: Cut, later: Cut) -> bool:
    """Tell if a recording goes on without a cut from one part to the next one."""
    return earlier.to == later.from_ and replace(earlier, from_=0, to=1, note="") == replace(
        later, from_=0, to=1, note=""
    )


def without_marks(cuts: Iterable[Cut]) -> list[Cut]:
    """Undo an earlier search: every mark becomes a piece of the part around it again."""
    joined: list[Cut] = []
    was_marked = False
    for cut in cuts:
        is_marked = bool(reason_of(cut))
        part = replace(cut, note="") if is_marked else cut
        notes = {note for note in (joined[-1].note if joined else "", part.note) if note}
        if joined and (was_marked or is_marked) and len(notes) < 2 and _touch(joined[-1], part):
            joined[-1] = replace(joined[-1], to=part.to, note="".join(notes))
        else:
            joined.append(part)
        was_marked = is_marked
    return joined


def add(cuts: Iterable[Cut], heard: Mapping[str, Sequence[SpokenWord]], filler_words: Sequence[str]) -> list[Cut]:
    """Search the words of every recording again and give each mark a part of its own.

    Words that the list does not play do not count, so a sentence is no repeated take when the other one is gone.
    """
    parts = without_marks(cuts)
    marks = {}
    for file, words in heard.items():
        times = [(cut.from_, cut.to) for cut in parts if cut.file == file]
        played = [word for word in words if any(start <= (word.start + word.end) / 2 < end for start, end in times)]
        marks[file] = find(played, filler_words)
    return [part for cut in parts for part in _split(cut, marks.get(cut.file, ()))]
