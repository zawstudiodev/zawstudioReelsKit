"""The words that a film does not show or play: the list ``data/mask.json`` and the moments where they are hidden.

The recording and the files with the captions always keep the words. They are hidden only on their way to the film.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from reelskit.project import captions, hidden_words
from reelskit.project.captions import Caption
from reelskit.project.hidden_words import Place
from reelskit.schema import SpecError, build, read_object
from reelskit.sound.bleep import bleep_level, without

FILE_NAME = "mask.json"
EXAMPLE = '{"words": ["damn", "Smith"], "style": "stars", "sound": "bleep"}'
BLEEP = "bleep"
SOUNDS = (BLEEP, "mute")


@dataclass(frozen=True, slots=True)
class MaskFile:
    """The list of a project. ``style`` changes the captions and ``sound`` what people hear instead of a word."""

    words: tuple[str, ...]
    style: str = hidden_words.STYLES[0]
    sound: str = BLEEP

    def __post_init__(self) -> None:
        if empty := [entry for entry in self.words if not hidden_words.has_letters(entry)]:
            raise ValueError(f"every word needs a letter or a digit, not '{empty[0]}'")
        if self.style not in hidden_words.STYLES:
            raise ValueError(f"style must be {' or '.join(hidden_words.STYLES)}, not '{self.style}'")
        if self.sound not in SOUNDS:
            raise ValueError(f"sound must be {' or '.join(SOUNDS)}, not '{self.sound}'")


@dataclass(frozen=True, slots=True)
class Moment:
    """A hidden piece of one caption. Without ``exact`` nobody knows its time, so it lasts as long as the caption."""

    caption: int
    start: float
    end: float
    word: str
    shown: str
    exact: bool


@dataclass(frozen=True, slots=True)
class Masked:
    """Captions as the film shows them, and the entries of the list that no caption holds."""

    captions: tuple[Caption, ...] = ()
    moments: tuple[Moment, ...] = ()
    unused: tuple[str, ...] = ()


def _time(caption: Caption, places: Sequence[slice], piece: Place) -> tuple[float, float]:
    """Return the time from the start of the first word of a piece to the end of its last one.

    A word without an end lasts until a later one starts. So does a word without any length, which speech models write
    when they are not sure.
    """
    inside = [index for index, place in enumerate(places) if place.start < piece[1] and place.stop > piece[0]]
    first, last = caption.words[inside[0]], caption.words[inside[-1]]
    if last.end is not None and last.end > last.start:
        return first.start, last.end
    return first.start, min([word.start for word in caption.words if word.start > last.start] + [caption.end])


def _composed(caption: Caption) -> Caption:
    words = tuple(replace(word, text=hidden_words.composed(word.text)) for word in caption.words)
    return replace(caption, text=hidden_words.composed(caption.text), words=words)


def _masked(number: int, caption: Caption, pieces: Sequence[Place], style: str) -> tuple[Caption, list[Moment]]:
    """Hide the pieces of one caption. Words that do not make up its text are left out, because they could show one."""
    text = hidden_words.hide(caption.text, pieces, style)
    places = captions.word_places(caption.text, [word.text for word in caption.words]) if caption.words else None
    moments = []
    for piece in pieces:
        start, end = _time(caption, places, piece) if places else (caption.start, caption.end)
        word, shown = (" ".join(full[slice(*piece)].split()) for full in (caption.text, text))
        moments.append(Moment(number, start, end, word, shown, exact=bool(places)))
    words = [replace(word, text=text[place]) for word, place in zip(caption.words, places or (), strict=False)]
    return replace(caption, text=text, words=tuple(words)), moments


def apply(rules: MaskFile, items: Sequence[Caption]) -> Masked:
    """Hide the listed words in captions and return the moments when they are spoken."""
    found = hidden_words.find(rules.words, [item.text for item in items])
    shown = list(items)
    moments: list[Moment] = []
    for index, pieces in enumerate(found.places):
        if pieces:
            shown[index], added = _masked(index + 1, _composed(items[index]), pieces, rules.style)
            moments += added
    return Masked(tuple(shown), tuple(moments), found.unused)


@dataclass(frozen=True, slots=True)
class WordMask:
    """The list of a film together with the captions that hold the times of its words."""

    rules: MaskFile
    captions: Path

    def read(self) -> Masked:
        """Return the captions of the film as it shows them. Without a file there is nothing to hide."""
        items = captions.load(self.captions) if self.captions.is_file() else []
        return apply(self.rules, items)

    def sound_filter(self, lufs: float | None = None) -> str:
        """Return the filter that takes the words out of a sound, with a tone for this loudness, or in silence."""
        level = bleep_level(lufs) if lufs is not None and self.rules.sound == BLEEP else 0
        return without(((moment.start, moment.end) for moment in self.read().moments), level)

    def problems(self, duration: float | None = None) -> list[str]:
        """Check the times of the captions, because a wrong one would leave a word in the sound."""
        try:
            items = captions.load(self.captions) if self.captions.is_file() else []
        except SpecError as error:
            return error.problems
        found = captions.text_problems(items) + captions.timing_problems(items, duration)
        return [f"{self.captions.name}: {problem}" for problem in found]


def shown(mask: WordMask | None, items: Sequence[Caption]) -> list[Caption]:
    """Return captions as the film shows them."""
    return list(items if mask is None else apply(mask.rules, items).captions)


def load(film: Path, own: Path | None = None) -> WordMask | None:
    """Read the list next to a film file. No file and an empty list hide nothing, so both give None.

    ``own`` is the caption file that the film names itself.
    """
    path = film.with_name(FILE_NAME)
    if not path.is_file():
        return None
    rules = build(MaskFile, read_object(path), FILE_NAME)
    return WordMask(rules, own or film.with_name(captions.FILE_NAME)) if rules.words else None
