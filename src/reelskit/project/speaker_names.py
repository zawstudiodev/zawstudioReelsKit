"""Finds out who speaks in imported captions, from WebVTT voices or from names such as ``ANNA: Hello``."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import replace

from reelskit.project.caption_marks import is_sound
from reelskit.project.captions import SOUND, Caption, CaptionFile
from reelskit.project.speakers import Speaker, free_color, new_key

TURNS = ("-", "\N{EN DASH}", "\N{EM DASH}", ">>")
MIN_NAMES = 2
MAX_NAME_WORDS = 3
_NAME = re.compile(r"^[ \t]*(?:>>[ \t]*)?([^\W\d_][\w .'\u2019-]{0,29}):\s+(?=\S)", re.MULTILINE)


def _names(text: str) -> list[re.Match[str]]:
    """Find names in capital letters at the start of a line. ``Remember:`` can start a sentence, so it is no name."""
    return [found for found in _NAME.finditer(text) if found[1].isupper() and len(found[1].split()) <= MAX_NAME_WORDS]


def _without_name(caption: Caption, name: re.Match[str]) -> Caption:
    words = caption.words[len(name[0].split()) :]
    return replace(caption, text=caption.text[name.end() :], words=words, speaker=name[1].strip())


def read_names(captions: list[Caption]) -> list[Caption]:
    """Move the names from the texts to ``speaker``. A name counts for the next captions too, until another one speaks.

    One name alone in a file is more often a word such as ``NOTE:``. A caption with the names of two people keeps them.
    A sound such as ``[door slams]`` belongs to nobody without a name, and the same person speaks after it.
    """
    found = [_names(caption.text) for caption in captions]
    if sum(map(len, found)) < MIN_NAMES or any(caption.speaker for caption in captions):
        return captions
    result: list[Caption] = []
    speaker = None
    for caption, names in zip(captions, found, strict=True):
        if len(names) == 1 and names[0].start() == 0:
            result.append(_without_name(caption, names[0]))
        elif names or caption.text.startswith(TURNS):
            result.append(caption)
            speaker = None
        elif is_sound(caption.text):
            result.append(caption)
        else:
            result.append(replace(caption, speaker=speaker))
        speaker = names[-1][1].strip() if names else speaker
    return result


def with_keys(captions: list[Caption], known: Mapping[str, Speaker]) -> CaptionFile:
    """Give every name a key and a color. A person from the ``known`` speakers keeps both."""
    speakers = dict(known)
    keys = {speaker.name.casefold(): key for key, speaker in known.items()}
    for name in dict.fromkeys(caption.speaker for caption in captions if caption.speaker):
        if name.casefold() not in keys:
            keys[name.casefold()] = key = new_key(name, speakers)
            speakers[key] = Speaker(name, free_color(speakers.values()))
    named = [replace(caption, speaker=caption.speaker and keys[caption.speaker.casefold()]) for caption in captions]
    used = {caption.speaker for caption in named}
    return CaptionFile(tuple(named), {key: speaker for key, speaker in speakers.items() if key in used})


def summary(file: CaptionFile) -> str:
    """Count the captions of every person, so that a wrong name can be seen at once."""
    counts = Counter(caption.speaker for caption in file.captions)
    people = [f"{speaker.name} {counts[key]}" for key, speaker in file.speakers.items()]
    speech = [(n, caption) for n, caption in enumerate(file.captions, start=1) if caption.kind != SOUND]
    nobody = [number for number, caption in speech if caption.speaker is None]
    rest = [f"without a speaker {len(nobody)}, the first is caption {nobody[0]}"] if nobody else []
    return f"captions of each speaker: {', '.join(people + rest)}"
