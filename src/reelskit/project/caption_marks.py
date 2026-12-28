"""Marks in the text of a caption: ``*word*`` for a key word and ``:name:`` for a picture.

``motion/runtime/caption-marks.js`` reads the same marks.
"""

from __future__ import annotations

import re

KEY = re.compile(r"(?<![\w*])\*(?![\s*])([^*]*?[^\s*])\*(?![\w*])")
EMOJI = re.compile(r"(?<!\w):[a-z][a-z0-9_-]*:(?!\w)")
_SPACES = re.compile(" {2,}")
_PICTOGRAPH = re.compile("[\U0001f000-\U0001faff]|[\u2600-\u27bf\u2b00-\u2bff]\ufe0f")
_TOKEN = re.compile(r"\d(?:[\d.,:]*\d)?%?|[^\W\d_](?:[\w'-]*\w)?")
_SENTENCE_END = (".", "!", "?", "…")


def _without_pictures(line: str) -> str:
    return _SPACES.sub(" ", EMOJI.sub("", line)).strip() if EMOJI.search(line) else line


def plain(text: str) -> str:
    """Return the text that a viewer reads. A text without marks does not change."""
    unmarked = KEY.sub(r"\1", text)
    if not EMOJI.search(unmarked):
        return unmarked
    return "\n".join(filter(None, map(_without_pictures, unmarked.split("\n"))))


def plain_words(text: str, words: list[str]) -> list[str]:
    """Return each word of a marked text without its marks. A word that is only a picture becomes empty.

    A mark can span several words, so the stars are taken from a word only when the text has a key word.
    """
    marked = KEY.search(text) is not None
    return [_without_pictures(word.replace("*", "") if marked else word) for word in words]


def system_emoji(texts: list[str]) -> list[str]:
    """Return a note for each caption with an emoji character, which every system draws with its own pictures."""
    return [
        f"caption {number}: the emoji {''.join(dict.fromkeys(found))} looks different on each system, "
        "write it as :name: and put a picture in emoji/name.png"
        for number, text in enumerate(texts, 1)
        if (found := _PICTOGRAPH.findall(text))
    ]


def keywords(texts: list[str]) -> list[list[str]]:
    """Suggest key words for each text: numbers, names in capitals and words with a capital inside a sentence.

    Words that are already marked are not suggested.
    """
    found: list[list[str]] = []
    opening = True
    for text in texts:
        suggested: list[str] = []
        rest = EMOJI.sub("", KEY.sub(" ", text))
        end = 0
        for match in _TOKEN.finditer(rest):
            word, between = match[0], rest[end : match.start()]
            opening = opening or any(mark in between for mark in _SENTENCE_END)
            capital = word[0].isupper() and len(word) > 1 and (not opening or word.isupper())
            if word[0].isdigit() or capital:
                suggested.append(word)
            opening, end = False, match.end()
        opening = opening or rest.rstrip().endswith(_SENTENCE_END)
        found.append(list(dict.fromkeys(suggested)))
    return found
