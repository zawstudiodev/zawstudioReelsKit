"""Reads the marks in the text of a caption: ``*word*`` for a key word and ``:name:`` for a picture.

``motion/runtime/caption-marks.js`` reads them in the same way for the pages of animated films. The brackets of a sound
such as ``[door slams]`` are a sign too, but people see them.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

_PICTURE = re.compile(r"(?<!\w):([A-Za-z][A-Za-z0-9_-]*):(?!\w)")
_KEY = re.compile(r"(?<![\w*:])\*(?![\s*])([^*]+)(?<!\s)\*(?![\w*])")
_SOUND = re.compile(r"\s*(?:\[[^\[\]]+\]\s*)+")
_PLACE = "\0"
_LEFT_OUT = re.compile(rf"[ \t]*{_PLACE}")


def pictures(text: str) -> list[str]:
    """Return the names of the pictures in their order. Small and capital letters mean the same picture."""
    return [name.lower() for name in _PICTURE.findall(text)]


def key_words(text: str) -> list[str]:
    """Return the marked words or phrases as people read them."""
    return [plain(words) for words in _KEY.findall(_PICTURE.sub(_PLACE, text))]


def has_sign(word: str) -> bool:
    """Tell if a single word holds a mark or a part of one."""
    return "*" in word or _PICTURE.search(word) is not None


def plain_words(text: str, words: Iterable[str]) -> list[str]:
    """Take the marks out of words that together make up the text. A word that was only a picture becomes empty."""
    hidden = _PICTURE.sub(lambda mark: _PLACE * len(mark[0]), text)
    signs = {place for mark in _KEY.finditer(hidden) for place in (mark.start(), mark.end() - 1)}
    shown = ("" if letter == _PLACE or place in signs else letter for place, letter in enumerate(hidden))
    letters = (letter for letter in shown if not letter.isspace())
    return ["".join(next(letters, "") for _ in word) for word in words]


def plain(text: str) -> str:
    """Return the text as people read it. A line that held only a picture goes away with it."""
    shown = _KEY.sub(r"\1", _PICTURE.sub(_PLACE, text))
    if _PLACE not in shown:
        return shown
    lines = [line for line in shown.split("\n") if _PLACE not in line or line.replace(_PLACE, "").strip()]
    return "\n".join(_LEFT_OUT.sub("", line).strip() if _PLACE in line else line for line in lines)


def is_sound(text: str) -> bool:
    """Tell if a caption describes sounds and nobody speaks in it. ``[...]`` is still without a description."""
    shown = plain(text)
    return _SOUND.fullmatch(shown) is not None and any(map(str.isalnum, shown))
