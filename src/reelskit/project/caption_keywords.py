"""Suggests the key words of captions: numbers, names and words in capital letters."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

from reelskit.project.caption_marks import has_sign, key_words, plain

NUMBER, NAME, CAPITALS = "number", "name", "capital letters"
_NUMBER = re.compile(r"[-+]?[$€£]?\d+([.,:/\N{EN DASH}-]\d+)*(%|[^\W\d_]{1,3})?")
_WORD = re.compile(r"tys\.|([-+]?[$€£]?\d|[^\W_])(\S*[\w%€$£])?|[%€$£]")
_SENTENCE_END = re.compile(r"[.!?:\N{HORIZONTAL ELLIPSIS}]\W*$")
_SHORT_FORM = re.compile(r"I['\N{RIGHT SINGLE QUOTATION MARK}]\w+")
_TIME_UNITS = {"h", "min", "s"}
_MONEY = {"%", "€", "$", "£", "zł", "gr", "pln", "eur", "usd", "gbp", "tys", "tys.", "mln", "mld"}
_MEASURES = {"mm", "cm", "m", "km", "g", "kg", "t", "ml", "l"}
_UNITS = _TIME_UNITS | _MONEY | _MEASURES


@dataclass(frozen=True, slots=True)
class KeyWord:
    """A suggested word or phrase: its place in the text of a caption and why it matters."""

    start: int
    end: int
    reason: str


def _reason(word: str, earlier: str, starts_sentence: bool, is_loud: bool) -> str:
    """Say what makes a word a key word. A caption all in capital letters has none that stand out."""
    if _NUMBER.fullmatch(word):
        return NUMBER
    if earlier == NUMBER and word.lower() in _UNITS:
        return NUMBER
    if sum(map(str.isalpha, word)) < 2 or not word[0].isupper() or _SHORT_FORM.fullmatch(word):
        return ""
    if word.isupper():
        return "" if is_loud else CAPITALS
    return "" if starts_sentence else NAME


def _words(text: str) -> Iterator[KeyWord]:
    """Go through the words without the signs around them. A dash alone starts a new sentence, as in a dialogue."""
    is_loud = text == text.upper()
    starts_sentence, earlier = True, ""
    for token in re.finditer(r"\S+", text):
        word = None if has_sign(token[0]) else _WORD.search(token[0])
        starts_sentence = starts_sentence or token[0].startswith(("-", "\N{EN DASH}", "\N{EM DASH}"))
        earlier = _reason(word[0], earlier, starts_sentence, is_loud) if word else ""
        if word:
            yield KeyWord(token.start() + word.start(), token.start() + word.end(), earlier)
        starts_sentence = word is None or _SENTENCE_END.search(token[0]) is not None


def _joined(text: str) -> list[KeyWord]:
    """Join neighbors of one kind into a phrase, such as a price with its currency or a first and a last name."""
    phrases: list[KeyWord] = []
    for word in _words(text):
        last = phrases[-1] if phrases else None
        if last and last.reason == word.reason and not text[last.end : word.start].strip():
            phrases[-1] = KeyWord(last.start, word.end, last.reason)
        else:
            phrases.append(word)
    return [phrase for phrase in phrases if phrase.reason]


def _marked(text: str, phrase: KeyWord) -> str:
    return f"{text[: phrase.start]}*{text[phrase.start : phrase.end]}*{text[phrase.end :]}"


def _can_mark(text: str, phrase: KeyWord) -> bool:
    marked = _marked(text, phrase)
    return plain(marked) == plain(text) and key_words(marked) == [text[phrase.start : phrase.end]]


def suggest(text: str) -> list[KeyWord]:
    """Return the words of a caption that a viewer should notice. One with a marked word already is left alone."""
    return [] if key_words(text) else [phrase for phrase in _joined(text) if _can_mark(text, phrase)]


def mark(text: str) -> str:
    """Put the marks around every suggested word."""
    for phrase in reversed(suggest(text)):
        text = _marked(text, phrase)
    return text
