"""Breaks long captions into balanced lines, and into more captions when two lines are not enough."""

from __future__ import annotations

import re
from itertools import pairwise
from typing import Any

from reelskit.project.caption_marks import KEY, plain
from reelskit.standards import MAX_CAPTION_LINES

TIME_DIGITS = 3
_TURNS = ("-", "\N{EN DASH}", "\N{EM DASH}", ">>")
_OPENING = (
    "\"'([\N{DOUBLE LOW-9 QUOTATION MARK}\N{LEFT DOUBLE QUOTATION MARK}\N{LEFT-POINTING DOUBLE ANGLE QUOTATION MARK}"
)
_OWN_FIELDS = {"start", "end", "text", "words"}

type Values = dict[str, Any]


def starts_turn(text: str) -> bool:
    """Tell if a text starts with a sign of a new speaker: a hyphen, ``>>`` or a name such as ``ANNA:``."""
    name, colon, _ = text.partition(":")
    return text.lstrip().startswith(_TURNS) or (colon != "" and name.isupper())


def _width(text: str) -> int:
    """Return the number of characters that a viewer sees, without the marks of key words and pictures."""
    return len(plain(text))


def _one_letter(word: str) -> bool:
    letter = word.lstrip(_OPENING)
    return len(letter) == 1 and letter.isalpha()


def _fits(text: str, width: int) -> bool:
    lines = text.splitlines()
    return (
        len(lines) <= MAX_CAPTION_LINES
        and all(_width(line) <= width for line in lines)
        and not any(_one_letter(line.split()[-1]) for line in lines[:-1] if line.split())
    )


def _lines(words: list[str], width: int, keep_letters: bool) -> str | None:
    """Return the words as one line or two balanced lines, or None when they do not fit."""
    joined = " ".join(words)
    if _width(joined) <= width or len(words) == 1:
        return joined
    choices = []
    for place in range(1, len(words)):
        first, second = " ".join(words[:place]), " ".join(words[place:])
        if max(_width(first), _width(second)) <= width and not (keep_letters and _one_letter(words[place - 1])):
            choices.append((max(_width(first), _width(second)), _width(first) > _width(second), f"{first}\n{second}"))
    return min(choices)[2] if choices else None


def _pages(words: list[str], width: int, keep_letters: bool = True) -> list[tuple[int, int, str]]:
    """Return the first word, the word after the last one and the text of every page.

    The pages are as few as possible and, among those, as equal in length as possible.
    """
    best: list[tuple[int, int, list[tuple[int, int, str]]] | None] = [(0, 0, [])]
    for after in range(1, len(words) + 1):
        found = None
        for first in range(after - 1, -1, -1):
            length = _width(" ".join(words[first:after]))
            if after - first > 1 and length > width * MAX_CAPTION_LINES + 1:
                break
            before = best[first]
            text = _lines(words[first:after], width, keep_letters)
            if before is None or text is None:
                continue
            if keep_letters and after < len(words) and _one_letter(words[after - 1]):
                continue
            choice = (before[0] + 1, before[1] + length**2, [*before[2], (first, after, text)])
            if found is None or choice[:2] < found[:2]:
                found = choice
        best.append(found)
    last = best[-1]
    return last[2] if last else _pages(words, width, keep_letters=False)


def _tokens(text: str, words: list[Values]) -> tuple[list[str], list[list[Values]]]:
    """Return the parts of a text that cannot be broken, with the word times that start in each of them.

    The words between two stars stay together, so no page ends with a star that has no pair.
    """
    spans = [found.span() for found in re.finditer(r"\S+", text)]
    places = []
    end = 0
    for word in words:
        start = text.index(word["text"], end)
        end = start + len(word["text"])
        places.append((start, end, word))
    whole = [found.span() for found in KEY.finditer(text)]
    for start, end in [*((start, end) for start, end, _ in places), *whole]:
        inside = [span for span in spans if span[0] < end and start < span[1]]
        if len(inside) > 1:
            first = spans.index(inside[0])
            spans[first : first + len(inside)] = [(inside[0][0], inside[-1][1])]
    tokens = [" ".join(text[start:end].split()) for start, end in spans]
    held = [[word for start, _, word in places if first <= start < end] for first, end in spans]
    return tokens, held


def _by_length(values: Values, texts: list[str]) -> list[float]:
    start, end = values["start"], values["end"]
    total = sum(map(len, texts))
    done = 0
    moments = []
    for text in texts[:-1]:
        done += len(text)
        moments.append(round(start + (end - start) * done / total, TIME_DIGITS))
    return moments


def _moments(values: Values, texts: list[str], held: list[list[Values]]) -> list[float]:
    """Return the start of every page and the end of the last one.

    A page starts with its first word. Without word times the pages share the time by their number of characters.
    """
    start, end = values["start"], values["end"]
    if all(held):
        moments = [start, *(words[0]["start"] for words in held[1:]), end]
        if all(earlier < later for earlier, later in pairwise(moments)):
            return moments
    return [start, *_by_length(values, texts), end]


def _word(word: Values, start: float, end: float) -> Values:
    changed = word | {"start": min(max(word["start"], start), end)}
    if "end" in word:
        changed["end"] = min(max(word["end"], changed["start"]), end)
    return changed


def wrap(values: Values, width: int) -> tuple[list[Values], str]:
    """Return one caption as captions of at most two lines, and why it could not be changed."""
    text = values["text"]
    if _fits(text, width):
        return [values], ""
    if any(starts_turn(line) for line in text.splitlines()[1:]):
        return [values], "not wrapped, a new speaker starts inside it: split it yourself"
    words = values.get("words", [])
    tokens, held = _tokens(text, words)
    pages = _pages(tokens, width)
    note = ""
    if long := [token for token in tokens if _width(token) > width]:
        note = f"the word '{long[0]}' is longer than {width} characters and stays on one line"
    if len(pages) == 1:
        return [values | {"text": pages[0][2]}], note
    nested = sorted(
        name for name, value in values.items() if isinstance(value, (list, dict)) and name not in _OWN_FIELDS
    )
    if nested:
        return [values], f"not split, its field {nested[0]} may point at words"
    texts = [page[2] for page in pages]
    page_words = [[word for place in range(first, after) for word in held[place]] for first, after, _ in pages]
    moments = _moments(values, texts, page_words)
    result = []
    for text, inside, (start, end) in zip(texts, page_words, pairwise(moments), strict=True):
        page = values | {"start": start, "end": end, "text": text}
        if words:
            page["words"] = [_word(word, start, end) for word in inside]
        result.append(page)
    return result, note
