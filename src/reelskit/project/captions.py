from __future__ import annotations

import codecs
import json
import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import asdict, dataclass, field, fields, replace
from itertools import pairwise
from pathlib import Path
from typing import Any

from reelskit.film.font import FontError, describe, load_font
from reelskit.project.caption_marks import has_sign, is_sound, plain
from reelskit.project.speakers import Speaker, key_problem
from reelskit.schema import build, read_object
from reelskit.standards import POLISH_READING_SPEED_CPS, READING_SPEED_CPS

FILE_NAME = "captions.json"
FALLBACK_ENCODING = "cp1250"
STREAM_WORDS = 3
STREAM_GAP_S = 0.2
SPEECH, SOUND = KINDS = ("speech", "sound")
_ARROW = "-->"
_TIME = r"(?:(\d+):)?([0-5]?\d):([0-5]?\d)[,.](\d{1,3})"
_TIMES = re.compile(rf"\s*{_TIME}\s*{_ARROW}\s*{_TIME}(\s.*)?")
_STYLE = re.compile(r"</?[a-zA-Z][^>]*>|\{\\[^}]*\}")
_POLISH = re.compile("[ąćęłńóśźż]", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class Word:
    text: str
    start: float


@dataclass(frozen=True, slots=True)
class Caption:
    """One caption. ``words`` holds the start of every word when the source file has word times.

    ``speaker`` is a key in the ``speakers`` of the file. Right after a file was read it is the name in that file.
    The kind ``sound`` describes in square brackets what a viewer cannot hear, such as ``[door slams]``.
    """

    start: float
    end: float
    text: str
    words: tuple[Word, ...] = ()
    speaker: str | None = None
    kind: str = SPEECH

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"kind must be one of: {', '.join(KINDS)}")


@dataclass(frozen=True, slots=True)
class CaptionFile:
    captions: tuple[Caption, ...]
    speakers: Mapping[str, Speaker] = field(default_factory=dict)

    def __post_init__(self) -> None:
        problems = [f"speakers: {problem}" for problem in map(key_problem, self.speakers) if problem]
        problems += _missing_speakers(self)
        if problems:
            raise ValueError("; ".join(problems))


def _missing_speakers(file: CaptionFile) -> list[str]:
    places: dict[str, list[int]] = {}
    for number, caption in enumerate(file.captions, start=1):
        if caption.speaker is not None and caption.speaker not in file.speakers:
            places.setdefault(caption.speaker, []).append(number)
    entries = {key: {"name": key} for key in places}
    known = f"it has {', '.join(file.speakers)}" if file.speakers else ""
    advice = known or f'add "speakers": {json.dumps(entries, ensure_ascii=False)} to the file'
    return [
        f"caption {numbers[0]}{f', the first of {len(numbers)}' if len(numbers) > 1 else ''}: "
        f"speaker '{key}' is not in speakers, {advice}"
        for key, numbers in places.items()
    ]


def clock(second: float) -> str:
    minutes, rest = divmod(round(abs(second), 3), 60)
    return f"{'-' if second < 0 else ''}{int(minutes)}:{rest:06.3f}"


def _label(number: int, caption: Caption) -> str:
    return f"caption {number} ({clock(caption.start)} to {clock(caption.end)})"


def decode(content: bytes) -> tuple[str, str]:
    """Return the text and its encoding. Old subtitle editors save Polish text as Windows-1250."""
    if content.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return content.decode("utf-16"), "UTF-16"
    try:
        return content.decode("utf-8-sig"), "UTF-8"
    except UnicodeDecodeError:
        return content.decode(FALLBACK_ENCODING), "Windows-1250"


def _seconds(hours: str | None, minutes: str, seconds: str, fraction: str) -> float:
    return int(hours or 0) * 3600 + int(minutes) * 60 + int(seconds) + int(fraction.ljust(3, "0")) / 1000


def read_time(text: str) -> float | None:
    """Return the seconds of one time from an SRT, WebVTT or ASS file, or None when it cannot be read."""
    found = re.fullmatch(_TIME, text.strip())
    return _seconds(*found.groups()) if found else None


def parse_srt(text: str) -> tuple[list[Caption], list[str]]:
    """Read SRT blocks and list the ones that cannot be used. Styling tags are removed."""
    captions: list[Caption] = []
    problems: list[str] = []
    last = "at the start of the file"
    blocks = [block.strip().splitlines() for block in re.split(r"\n[ \t]*\n", "\n".join(text.splitlines()))]
    for number, lines in enumerate(filter(None, blocks), start=1):
        body = lines[1:] if lines[0].strip().isdigit() and len(lines) > 1 else lines
        times = _TIMES.fullmatch(body[0])
        if times is None:
            reason = "cannot read the time" if _ARROW in body[0] else "text without a time"
            problems.append(f"caption {number}, {last}: {reason}: '{body[0].strip()[:40]}'")
            continue
        words = _STYLE.sub("", "\n".join(line.strip() for line in body[1:])).strip()
        caption = Caption(_seconds(*times.groups()[:4]), _seconds(*times.groups()[4:8]), words)
        last = f"after {clock(caption.end)}"
        if _ARROW in words:
            problems.append(f"{_label(number, caption)}: an empty line is missing before the next caption")
        elif not words:
            problems.append(f"{_label(number, caption)}: has no text")
        captions.append(caption)
    if not captions and not problems:
        problems.append("the file has no captions")
    return captions, problems


def _words_fit(caption: Caption) -> bool:
    """Tell if the words make up the text in their order. Only spaces, line breaks and marks may stand between them."""
    rest = plain(caption.text).lstrip()
    for word in caption.words:
        if not word.text or not rest.startswith(word.text):
            return False
        rest = rest.removeprefix(word.text).lstrip()
    return not (caption.words and rest)


def text_problems(captions: list[Caption]) -> list[str]:
    problems: list[str] = []
    for number, caption in enumerate(captions, start=1):
        if not plain(caption.text).strip():
            problems.append(f"{_label(number, caption)}: has no text")
        elif caption.kind == SOUND and not is_sound(caption.text):
            problems.append(f"{_label(number, caption)}: describe the sound in square brackets, such as [door slams]")
        elif not _words_fit(caption):
            marks = ", without the marks * and :name:" if any(has_sign(word.text) for word in caption.words) else ""
            problems.append(
                f"{_label(number, caption)}: words must hold every word of the text in the same order{marks}"
            )
    return problems


def _word_problems(caption: Caption) -> list[str]:
    earliest = caption.start
    for word in caption.words:
        if not earliest <= word.start < caption.end:
            limits = f"from {clock(earliest)} and before {clock(caption.end)}"
            return [f"the word '{word.text}' must start {limits}, not at {clock(word.start)}"]
        earliest = word.start
    return []


def timing_problems(captions: list[Caption], duration: float | None) -> list[str]:
    problems: list[str] = []
    for number, caption in enumerate(captions, start=1):
        if caption.start < 0:
            problems.append(f"{_label(number, caption)}: starts before the film")
        if caption.end <= caption.start:
            problems.append(f"{_label(number, caption)}: ends before it starts")
        if duration is not None and caption.end > duration:
            problems.append(f"{_label(number, caption)}: ends after the film, which lasts {clock(duration)}")
        problems += [f"{_label(number, caption)}: {problem}" for problem in _word_problems(caption)]
    for number, (previous, caption) in enumerate(pairwise(captions), start=2):
        if caption.start < previous.end:
            problems.append(
                f"{_label(number, caption)}: overlaps caption {number - 1}, {clock(previous.end)} is its end"
            )
    return problems


def _follows(earlier: Caption, later: Caption) -> bool:
    same = (later.speaker, later.kind) == (earlier.speaker, earlier.kind)
    return same and later.start - earlier.end <= STREAM_GAP_S


def _phrases(captions: list[Caption]) -> Iterator[tuple[int, int, Caption]]:
    """Join captions of a few words that follow each other, because people read them as one sentence."""
    first = 1
    phrase: Caption | None = None
    short = False
    for number, caption in enumerate(captions, start=1):
        words = len(caption.text.split()) <= STREAM_WORDS
        if phrase and short and words and _follows(phrase, caption):
            phrase = replace(phrase, end=caption.end, text=f"{phrase.text} {caption.text}")
            continue
        if phrase:
            yield first, number - 1, phrase
        first, phrase, short = number, caption, words
    if phrase:
        yield first, len(captions), phrase


def reading_speed(captions: list[Caption]) -> int:
    """Return how many characters per second people can read. Polish letters anywhere mean Polish captions."""
    polish = any(_POLISH.search(caption.text) for caption in captions)
    return POLISH_READING_SPEED_CPS if polish else READING_SPEED_CPS


def reading_problems(captions: list[Caption]) -> list[str]:
    """List captions that disappear before most people can read them. Sounds do not count, the limit is for speech."""
    limit = reading_speed(captions)
    problems: list[str] = []
    for first, last, phrase in _phrases(captions):
        length, shown = len(phrase.text), phrase.end - phrase.start
        if phrase.kind == SPEECH and shown > 0 and length / shown > limit:
            name = (
                _label(first, phrase) if first == last else f"captions {first} to {last} (from {clock(phrase.start)})"
            )
            problems.append(f"{name}: {length} characters in {shown:.1f} s, readers need {length / limit:.1f} s")
    return problems


def font_problems(captions: list[Caption], root: Path, files: list[str]) -> list[str]:
    """List characters that none of the font files has, each once, with the first caption that needs one."""
    if not captions or not files:
        return []
    fonts = []
    for file in files:
        try:
            fonts.append(load_font(root / file))
        except FontError as error:
            return [f"{file} {error}, so the characters of the captions were not checked"]
    missing: dict[str, str] = {}
    for number, caption in enumerate(captions, start=1):
        first, *others = (font.missing(caption.text) for font in fonts)
        for char in first:
            if all(char in other for other in others):
                missing.setdefault(char, _label(number, caption))
    if not missing:
        return []
    place = f", first in {next(iter(missing.values()))}"
    return [describe(" and ".join(files), list(missing), place)]


def load_file(path: Path) -> CaptionFile:
    """Read the captions as they are written, with the marks of ``caption_marks``, and the people who speak in them."""
    return build(CaptionFile, read_object(path), path.name)


def load_marked(path: Path) -> list[Caption]:
    return list(load_file(path).captions)


def without_marks(captions: Iterable[Caption]) -> list[Caption]:
    return [replace(caption, text=plain(caption.text)) for caption in captions]


def load_shown(path: Path) -> CaptionFile:
    file = load_file(path)
    return replace(file, captions=tuple(without_marks(file.captions)))


def load(path: Path) -> list[Caption]:
    """Read the captions as people see them, for a text film, an export and everything else that shows their texts."""
    return list(load_shown(path).captions)


def _filled(value: Any) -> dict[str, Any]:
    """Return the fields of an object without those that hold their default."""
    defaults = {field.name: field.default for field in fields(value)}
    return {name: item for name, item in asdict(value).items() if item != defaults[name]}


def save(path: Path, captions: list[Caption], speakers: Mapping[str, Speaker] | None = None) -> None:
    people = {key: _filled(speaker) for key, speaker in (speakers or {}).items()}
    document = ({"speakers": people} if people else {}) | {"captions": [_filled(caption) for caption in captions]}
    path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
