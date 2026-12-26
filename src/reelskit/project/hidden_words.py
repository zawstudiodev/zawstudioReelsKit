"""Finds words of a list in texts that follow each other, such as captions, and hides them with stars."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import accumulate, pairwise
from unicodedata import category, east_asian_width, normalize

STAR = "*"
FIRST_LETTER = "first-letter"
STYLES = ("stars", FIRST_LETTER)
_RUN = re.compile(r"[\w*]+")
_ANY = r"\w*"

type Place = tuple[int, int]


@dataclass(frozen=True, slots=True)
class Found:
    """The places in each composed text that must be hidden, and the words that stand in no text."""

    places: tuple[tuple[Place, ...], ...]
    unused: tuple[str, ...]


def composed(text: str) -> str:
    """Return the text with every letter and its accent as one character, because some programs save them as two."""
    return normalize("NFC", text)


def has_letters(entry: str) -> bool:
    return any(map(str.isalnum, entry))


def _is_part_of_word(char: str) -> bool:
    return char.isalnum() or char == "_" or category(char).startswith("M")


def _gap(before: str, after: str) -> str:
    """Return what can stand between two characters: any signs between two digits, else nothing.

    A number is written in many ways, with spaces, hyphens or nothing between its digits.
    """
    return r"\W*" if before.isdigit() and after.isdigit() else ""


def _inside(run: str) -> str:
    """Return the pattern of a word without spaces. A star stands for any end, start or middle of a word."""
    parts = re.findall(r"\*+|[^*]", run)
    escaped = [_ANY if part[0] == STAR else re.escape(part) for part in parts]
    gaps = [_gap(before, after) for before, after in pairwise(parts)]
    return "".join(part + gap for part, gap in zip(escaped, [*gaps, ""], strict=True))


def _edge(char: str, rule: str) -> str:
    """Keep to whole words, but not in Chinese, Japanese and Korean, which write words without spaces."""
    return "" if east_asian_width(char) in "WF" else rule


def pattern(entry: str) -> re.Pattern[str]:
    """Return the pattern of one entry of the list. Any signs and line breaks can stand between its words."""
    runs = _RUN.findall(composed(entry))
    gaps = [_gap(before[-1], after[0]) or r"\W+" for before, after in pairwise(runs)]
    words = "".join(_inside(run) + gap for run, gap in zip(runs, [*gaps, ""], strict=True))
    start, end = _edge(runs[0][0], r"(?<!\w)"), _edge(runs[-1][-1], r"(?!\w)")
    return re.compile(f"{start}{words}{end}", re.IGNORECASE)


def _joined(places: list[Place]) -> list[Place]:
    joined: list[Place] = []
    for start, end in sorted(places):
        if joined and start < joined[-1][1]:
            joined[-1] = (joined[-1][0], max(end, joined[-1][1]))
        else:
            joined.append((start, end))
    return joined


def _own_part(text: str, start: int, end: int) -> Place | None:
    """Return the part of a place that lies in the text, without the signs and spaces around its words."""
    start, end = max(start, 0), min(end, len(text))
    while start < end < len(text) and category(text[end]).startswith("M"):
        end += 1
    inside = [index for index in range(start, end) if _is_part_of_word(text[index])]
    return (inside[0], inside[-1] + 1) if inside else None


def find(entries: Sequence[str], texts: Sequence[str]) -> Found:
    """Find the listed words. The texts count as one, so a name that is split between two of them is found too."""
    searched = tuple(map(composed, texts))
    whole = "\n".join(searched)
    found = {entry: [match.span() for match in pattern(entry).finditer(whole)] for entry in entries}
    places = _joined([place for spans in found.values() for place in spans])
    starts = accumulate((len(text) + 1 for text in searched), initial=0)
    own = tuple(
        tuple(part for start, end in places if (part := _own_part(text, start - first, end - first)))
        for text, first in zip(searched, starts, strict=False)
    )
    return Found(own, tuple(entry for entry, spans in found.items() if not spans))


def _stars(word: str, style: str) -> str:
    """Hide a word. A number and a word of one letter have no first letter that could stay."""
    keeps = style == FIRST_LETTER and len(word) > 1 and word[0].isalpha()
    return word[0] + STAR * (len(word) - 1) if keeps else STAR * len(word)


def hide(text: str, places: Sequence[Place], style: str) -> str:
    """Replace every character but spaces, so the text keeps its length and the times of its words still fit."""
    for start, end in places:
        hidden = re.sub(r"\S+", lambda word: _stars(word[0], style), text[start:end])
        text = text[:start] + hidden + text[end:]
    return text
