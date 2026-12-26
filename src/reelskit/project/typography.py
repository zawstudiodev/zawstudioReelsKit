"""Mistakes in a text that need no dictionary: double spaces, repeated words and wrong quotation marks."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass

QUOTES = {
    "cs": ("„“",),
    "de": ("„“", "»«"),
    "en": ("“”",),
    "es": ("“”", "«»"),
    "fr": ("«»",),
    "hu": ("„”", "»«"),
    "it": ("«»", "“”"),
    "pl": ("„”", "«»"),
    "pt": ("“”", "«»"),
    "ro": ("„”", "«»"),
    "sk": ("„“",),
    "uk": ("«»", "„“"),
}
EVERY_PAIR = tuple(dict.fromkeys(pair for pairs in QUOTES.values() for pair in pairs))
EXAMPLES = ("“”", "„”")
CONTEXT = 20
HIDDEN = "\ue000"
_SPACES = re.compile(r"(\S+)([ \u00a0]{2,})(?=(\S+))")
WORD = r"[^\W\d_]+(?:['\u2019-][^\W\d_]+)*"
_REPEATED = re.compile(rf"(?<![\w'\u2019-])({WORD})(?:\s+\1)+(?![\w'\u2019-])", re.IGNORECASE)
_MARK = r"""(?:,,|''|["„“”«»])"""
_INSIDE = rf"(?:(?!{_MARK}).)*?"
_QUOTATION = re.compile(rf"{_MARK}(?=\S)({_INSIDE})(?<=\S){_MARK}", re.DOTALL)
_SINGLE = re.compile(r"""(?:,,|''|(?<!\d)"|[„“”«»])""")


@dataclass(frozen=True, slots=True)
class Finding:
    """A possible mistake, its place in the text and what could stand there instead."""

    kind: str
    start: int
    text: str
    suggestions: tuple[str, ...] = ()


def double_spaces(text: str) -> Iterator[Finding]:
    """Find spaces between two words. Those at the start and the end of a line give Markdown its form."""
    for found in _SPACES.finditer(text):
        before, after = found[1][-CONTEXT:], found[3][:CONTEXT]
        yield Finding("space", found.start(2), f"{before}{found[2]}{after}", (f"{before} {after}",))


def repeated_words(text: str, accepts: Callable[[str], bool]) -> Iterator[Finding]:
    for found in _REPEATED.finditer(text):
        repeated = " ".join(found[0].split())
        if not accepts(repeated):
            yield Finding("repeated", found.start(), repeated, (found[1],))


def _hide_right_quotations(text: str, pairs: tuple[str, ...]) -> str:
    """Replace the marks of right quotations, the inner ones first. All other characters keep their place."""
    rules = [re.compile(rf"{pair[0]}({_INSIDE}){pair[1]}", re.DOTALL) for pair in pairs]
    before = ""
    while before != text:
        before = text
        for rule in rules:
            text = rule.sub(rf"{HIDDEN}\1{HIDDEN}", text)
    return text


def _shorten(text: str) -> str:
    """Leave out the middle of a long text, at the ends of words where it has any."""
    words = " ".join(text.split())
    if len(words) <= 2 * CONTEXT:
        return words
    start, end = words[: CONTEXT + 1], words[-CONTEXT - 1 :]
    return f"{start.rpartition(' ')[0] or start}...{end.partition(' ')[2] or end}"


def _around(text: str, start: int, end: int) -> tuple[str, str]:
    """Return whole words before and after a place."""
    before, after = text[max(start - CONTEXT, 0) : start], text[end : end + CONTEXT]
    if start > CONTEXT and text[start - CONTEXT - 1].isalnum():
        before = before.partition(" ")[2]
    if text[end + CONTEXT : end + CONTEXT + 1].isalnum():
        after = after.rpartition(" ")[0]
    return before, after


def wrong_quotations(text: str, language: str | None) -> Iterator[Finding]:
    """Find quotations with the marks of a typewriter or of another language, and marks without a pair.

    For a language that is not in ``QUOTES`` every pair of printed marks is right.
    """
    pairs = QUOTES.get(language or "", EVERY_PAIR)
    advice = pairs[:1] if language in QUOTES else EXAMPLES
    rest = _hide_right_quotations(text, pairs)
    while found := _QUOTATION.search(rest):
        first, end = found.span(1)
        inside = _shorten(text[first:end])
        marks = text[found.start() : first], text[end : found.end()]
        yield Finding("quotes", found.start(), inside.join(marks), tuple(inside.join(pair) for pair in advice))
        hidden = (HIDDEN * len(mark) for mark in marks)
        rest = _hide_right_quotations(rest[: found.start()] + found[1].join(hidden) + rest[found.end() :], pairs)
    for found in _SINGLE.finditer(rest):
        before, after = _around(text, *found.span())
        shown, fixed = (" ".join(f"{before}{mark}{after}".split()) for mark in (found[0], ""))
        yield Finding("open_quote", found.start(), shown, (fixed,))
