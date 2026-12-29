from __future__ import annotations

import codecs
import html
import json
import math
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from itertools import pairwise
from pathlib import Path
from typing import Any

from reelskit.film.font import FontError, describe, load_font
from reelskit.project.backup import write_file
from reelskit.project.caption_marks import plain, plain_words
from reelskit.schema import SpecError, build, read_object
from reelskit.standards import POLISH_READING_SPEED_CPS, READING_SPEED_CPS, SPEAKER_COLORS

FILE_NAME = "captions.json"
FALLBACK_ENCODING = "cp1250"
STREAM_WORDS = 3
STREAM_GAP_S = 0.2
_ARROW = "-->"
_TIME = r"(?:(\d+):)?([0-5]?\d):([0-5]?\d)[,.](\d{1,3})"
_TIMES = re.compile(rf"\s*{_TIME}\s*{_ARROW}\s*{_TIME}(\s.*)?")
_STYLE = re.compile(r"</?[a-zA-Z][^<>]*>|\{\\[^{}]*\}")
_VOICE = re.compile(r"<v(?:\.[^\s<>]*)?[ \t]+([^<>]+)>")
_COLOR = re.compile(r"#[0-9A-Fa-f]{6}")
SIDES = ("left", "right")
SPEECH, SOUND = KINDS = ("speech", "sound")
_BRACKETS = re.compile(r"\[[^\[\]]+\]")
_POLISH = re.compile("[ąćęłńóśźż]", re.IGNORECASE)
_ASS_MARKUP = re.compile(r"[{}]|\\[Nnh]")
_ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 384
PlayResY: 288

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, \
Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, \
MarginV, Encoding
Style: Default,Arial,16,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,1,0,2,10,10,10,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


@dataclass(frozen=True, slots=True)
class Word:
    """A word of a caption. ``end`` is known only when the words come from a recording."""

    text: str
    start: float
    end: float | None = None


@dataclass(frozen=True, slots=True)
class Caption:
    """One caption. ``words`` holds the start of every word when the source file has word times."""

    start: float
    end: float
    text: str
    words: tuple[Word, ...] = ()
    speaker: str | None = None
    kind: str = "speech"


@dataclass(frozen=True, slots=True)
class Speaker:
    """How the captions of one person look. ``side`` moves them to the left or the right."""

    color: str | None = None
    side: str | None = None


@dataclass(frozen=True, slots=True)
class CaptionFile:
    captions: tuple[Caption, ...]
    speakers: Mapping[str, Speaker] = field(default_factory=dict)


def is_sound(text: str) -> bool:
    """Tell if a text describes a sound, which is written in square brackets such as ``[upbeat music]``."""
    return _BRACKETS.fullmatch(plain(text).strip()) is not None


def voice_of(text: str) -> str | None:
    """Return the name in the WebVTT voice tag ``<v Name>`` of a cue, or None. A cue is the words of one person."""
    names = dict.fromkeys(html.unescape(name).strip() for name in _VOICE.findall(text))
    if len(names) > 1:
        raise ValueError(f"one caption has the voices of {' and '.join(names)}, make a caption for each")
    return next(iter(names), None)


def speakers_of(captions: Sequence[Caption], written: Mapping[str, Speaker]) -> dict[str, Speaker]:
    """Return every speaker of the captions. One without a color gets the next default color."""
    found: dict[str, Speaker] = {}
    for name in dict.fromkeys(caption.speaker for caption in captions if caption.speaker):
        speaker = written.get(name, Speaker())
        color = speaker.color or SPEAKER_COLORS[len(found) % len(SPEAKER_COLORS)]
        found[name] = replace(speaker, color=color)
    return found


def unmarked(caption: Caption) -> Caption:
    """Return the caption as a viewer reads it, without the marks of key words and pictures."""
    text = plain(caption.text)
    found = plain_words(caption.text, [word.text for word in caption.words])
    words = tuple(
        replace(word, text=new) for word, new in zip(caption.words, found, strict=True) if new or not word.text
    )
    return caption if (text, words) == (caption.text, caption.words) else replace(caption, text=text, words=words)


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
        try:
            speaker = voice_of("\n".join(body[1:]))
        except ValueError as error:
            problems.append(f"caption {number}, {last}: {error}")
            speaker = None
        caption = Caption(_seconds(*times.groups()[:4]), _seconds(*times.groups()[4:8]), words, speaker=speaker)
        last = f"after {clock(caption.end)}"
        if _ARROW in words:
            problems.append(f"{_label(number, caption)}: an empty line is missing before the next caption")
        elif not words:
            problems.append(f"{_label(number, caption)}: has no text")
        captions.append(caption)
    if not captions and not problems:
        problems.append("the file has no captions")
    return captions, problems


def _timestamp(milliseconds: int, separator: str) -> str:
    seconds, fraction = divmod(milliseconds, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}{separator}{fraction:03d}"


def _cue_text(caption: Caption, start: int, end: int) -> str:
    """Return the text for WebVTT. A word that starts later than the text before it gets a tag with its time."""
    parts: list[str] = []
    place, shown = 0, start
    for word in caption.words:
        found = caption.text.index(word.text, place)
        parts.append(caption.text[place:found])
        if (time := min(round(word.start * 1000), end - 1)) > shown:
            parts.append(f"<{_timestamp(time, '.')}>")
            shown = time
        parts.append(html.escape(word.text, quote=False))
        place = found + len(word.text)
    return "".join(parts) + html.escape(caption.text[place:], quote=False)


def export(captions: list[Caption], *, webvtt: bool, duration: float | None = None) -> str:
    """Write captions as SRT or WebVTT. Rounding never moves an end after the film, which lasts ``duration``."""
    if not captions:
        raise ValueError("the file has no captions")
    last = math.inf if duration is None else math.floor(round(duration * 1000, 6))
    blocks = ["WEBVTT"] if webvtt else []
    separator = "." if webvtt else ","
    for number, caption in enumerate(map(unmarked, captions), 1):
        start, end = round(caption.start * 1000), int(min(round(caption.end * 1000), last))
        if end <= start:
            raise ValueError(f"{_label(number, caption)}: too short after rounding to milliseconds")
        if any(not line.strip() for line in caption.text.splitlines()):
            raise ValueError(f"{_label(number, caption)}: an empty line would split the caption")
        if not webvtt and (_ARROW in caption.text or _STYLE.search(caption.text)):
            raise ValueError(f"{_label(number, caption)}: use WebVTT for literal tags or arrows")
        index = "" if webvtt else f"{number}\n"
        times = f"{_timestamp(start, separator)} {_ARROW} {_timestamp(end, separator)}"
        voice = f"<v {html.escape(caption.speaker, quote=False)}>" if webvtt and caption.speaker else ""
        blocks.append(f"{index}{times}\n{voice}{_cue_text(caption, start, end) if webvtt else caption.text}")
    return "\n\n".join(blocks) + "\n"


def _ass_time(centiseconds: int) -> str:
    seconds, fraction = divmod(centiseconds, 100)
    return f"{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d}.{fraction:02d}"


def export_ass(captions: list[Caption], *, duration: float | None = None) -> str:
    """Write captions as ASS with one default style. Rounding never moves an end after the film."""
    if not captions:
        raise ValueError("the file has no captions")
    last = math.inf if duration is None else math.floor(round(duration * 100, 6))
    lines: list[str] = []
    for number, caption in enumerate(map(unmarked, captions), 1):
        start, end = round(caption.start * 100), int(min(round(caption.end * 100), last))
        if end <= start:
            raise ValueError(f"{_label(number, caption)}: too short after rounding to centiseconds")
        if _ASS_MARKUP.search(caption.text):
            raise ValueError(f"{_label(number, caption)}: use WebVTT for literal braces or ASS codes")
        text = r"\N".join(caption.text.splitlines()).replace("\N{NO-BREAK SPACE}", r"\h")
        lines.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Default,,0,0,0,,{text}\n")
    return _ASS_HEADER + "".join(lines)


def transcript(captions: list[Caption]) -> str:
    """Write only the words, one caption on each line."""
    if not captions:
        raise ValueError("the file has no captions")
    return "".join(f"{' '.join(plain(caption.text).splitlines())}\n" for caption in captions)


def _words_fit(caption: Caption) -> bool:
    """Tell if the words make up the text in their order. Only spaces and line breaks may stand between them."""
    caption = unmarked(caption)
    rest = caption.text.lstrip()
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
            problems.append(f"{_label(number, caption)}: write a sound in square brackets, such as [upbeat music]")
        elif not _words_fit(caption):
            problems.append(f"{_label(number, caption)}: words must hold every word of the text in the same order")
    return problems


def _word_problems(caption: Caption) -> list[str]:
    earliest = caption.start
    for word in caption.words:
        if not earliest <= word.start < caption.end:
            limits = f"from {clock(earliest)} and before {clock(caption.end)}"
            return [f"the word '{word.text}' must start {limits}, not at {clock(word.start)}"]
        if word.end is not None and not word.start <= word.end <= caption.end:
            limits = f"from {clock(word.start)} to {clock(caption.end)}"
            return [f"the word '{word.text}' must end {limits}, not at {clock(word.end)}"]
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


def _phrases(captions: list[Caption]) -> Iterator[tuple[int, int, Caption]]:
    """Join captions of a few words that follow each other, because people read them as one sentence."""
    first = 1
    phrase: Caption | None = None
    short = False
    for number, caption in enumerate(captions, start=1):
        words = len(caption.text.split()) <= STREAM_WORDS and caption.kind == SPEECH
        follows = phrase and caption.speaker == phrase.speaker and caption.start - phrase.end <= STREAM_GAP_S
        if phrase and short and words and follows:
            phrase = replace(phrase, end=caption.end, text=f"{phrase.text} {caption.text}", words=())
            continue
        if phrase:
            yield first, number - 1, phrase
        first, phrase, short = number, caption, words
    if phrase:
        yield first, len(captions), phrase


def reading_speed(captions: list[Caption]) -> int:
    """Return how many characters per second people can read. Polish letters anywhere mean Polish captions."""
    return speed_for([caption.text for caption in captions])


def speed_for(texts: Sequence[str]) -> int:
    """Return the reading speed of the language of the texts, in characters for a second."""
    polish = any(_POLISH.search(text) for text in texts)
    return POLISH_READING_SPEED_CPS if polish else READING_SPEED_CPS


def reading_problems(captions: list[Caption]) -> list[str]:
    """List captions that disappear before most people can read them. Sounds are not speech, so they do not count."""
    captions = list(map(unmarked, captions))
    limit = reading_speed(captions)
    problems: list[str] = []
    for first, last, phrase in _phrases(captions):
        if phrase.kind == SOUND:
            continue
        length, shown = len(phrase.text), phrase.end - phrase.start
        if shown > 0 and length / shown > limit:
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
        first, *others = (font.missing(plain(caption.text)) for font in fonts)
        for char in first:
            if all(char in other for other in others):
                missing.setdefault(char, _label(number, caption))
    if not missing:
        return []
    place = f", first in {next(iter(missing.values()))}"
    return [describe(" and ".join(files), list(missing), place)]


def load_file(path: Path) -> CaptionFile:
    content = build(CaptionFile, read_object(path), path.name)
    problems = [
        f"{path.name}: captions item {number}: kind must be {' or '.join(KINDS)}, not {caption.kind}"
        for number, caption in enumerate(content.captions, start=1)
        if caption.kind not in KINDS
    ]
    for name, speaker in content.speakers.items():
        if speaker.color is not None and not _COLOR.fullmatch(speaker.color):
            problems.append(f"{path.name}: speakers {name}: color must be written as #RRGGBB, not {speaker.color}")
        if speaker.side is not None and speaker.side not in SIDES:
            problems.append(f"{path.name}: speakers {name}: side must be {' or '.join(SIDES)}, not {speaker.side}")
    if problems:
        raise SpecError(problems)
    return content


def load(path: Path) -> list[Caption]:
    return list(load_file(path).captions)


def to_values(caption: Caption) -> dict[str, Any]:
    """Return the fields of a caption for a JSON file, without the ones that are not known."""
    values = asdict(caption)
    values["words"] = [{name: value for name, value in word.items() if value is not None} for word in values["words"]]
    if not values["words"]:
        del values["words"]
    if values["speaker"] is None:
        del values["speaker"]
    if values["kind"] == SPEECH:
        del values["kind"]
    return values


def saved_speakers(path: Path) -> Mapping[str, Speaker]:
    """Return the speakers of the file that is saved now. A damaged file has none, its copy stays next to it."""
    try:
        return load_file(path).speakers
    except (OSError, ValueError):
        return {}


def save(path: Path, captions: list[Caption]) -> Path | None:
    """Save the captions and return the copy of the older ones, if there were any."""
    document: dict[str, Any] = {"captions": list(map(to_values, captions))}
    written = saved_speakers(path)
    if speakers := dict(written) | speakers_of(captions, written):
        document["speakers"] = {
            name: {key: value for key, value in asdict(speaker).items() if value is not None}
            for name, speaker in speakers.items()
        }
    content = json.dumps(document, ensure_ascii=False, indent=2)
    return write_file(path, f"{content}\n".encode())
