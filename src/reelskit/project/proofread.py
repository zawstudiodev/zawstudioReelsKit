"""Joins the checks of a text: spelling, spaces, repeated words and quotation marks."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from reelskit.project.spelling import OwnWords, Speller
from reelskit.project.texts import Part, Passage
from reelskit.project.typography import Finding, double_spaces, repeated_words, wrong_quotations


@dataclass(frozen=True, slots=True)
class Mistake:
    """A possible mistake with the file and the part of it that a person has to open."""

    file: Path
    part: Part
    finding: Finding


def _starts(passage: Passage) -> Iterator[int]:
    """Return where each part starts in the whole text, in which a line end separates the parts."""
    start = 0
    for part in passage.parts:
        yield start
        start += len(part.text) + 1


def _findings(passage: Passage, speller: Speller, own: OwnWords) -> Iterator[tuple[int, Finding]]:
    """Check the text as a whole, so that a mistake can start in one part and end in the next one."""
    text = "\n".join(part.text for part in passage.parts)
    language = speller.language_of(text)
    found = [
        *speller.unknown_words(text),
        *double_spaces(text),
        *repeated_words(text, own.accepts),
        *wrong_quotations(text, language[:2] if language else None),
    ]
    starts = list(_starts(passage))
    for finding in sorted(found, key=lambda finding: finding.start):
        yield sum(start <= finding.start for start in starts) - 1, finding


def proofread(passages: Iterable[Passage], speller: Speller, own: OwnWords) -> list[Mistake]:
    return [
        Mistake(passage.file, passage.parts[index], finding)
        for passage in passages
        for index, finding in _findings(passage, speller, own)
    ]


def not_reported(found: Iterable[Mistake], earlier: Iterable[Mistake]) -> list[Mistake]:
    """Leave out what the page of a film repeats, because it often shows the captions or the texts of a file."""
    known = {(mistake.finding.kind, mistake.finding.text.casefold()) for mistake in earlier}
    fresh = []
    for mistake in found:
        name = (mistake.finding.kind, mistake.finding.text.casefold())
        if name not in known:
            known.add(name)
            fresh.append(mistake)
    return fresh
