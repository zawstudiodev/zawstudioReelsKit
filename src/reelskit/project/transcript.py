"""Reads the words of a recording from captions that have a time for each word."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from reelskit.project import cut_captions
from reelskit.project.caption_edit import Values
from reelskit.sound.words import SpokenWord


def _words(caption: Values) -> Iterator[SpokenWord]:
    """Yield the words of a caption. One without an end lasts until the next one starts."""
    words = caption["words"]
    ends = [*(word["start"] for word in words[1:]), caption["end"]]
    for word, end in zip(words, ends, strict=True):
        yield SpokenWord(word["text"], word["start"], word.get("end", end))


def load(path: Path) -> list[SpokenWord]:
    captions = cut_captions.load(path)
    for number, caption in enumerate(captions, start=1):
        if not caption.get("words"):
            raise ValueError(f"{path.name}: caption {number} has no word times, so its words cannot be marked")
    return [word for caption in captions for word in _words(caption)]
