"""Finds spelling and typing mistakes in the texts of a project. It only reports them and changes nothing."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from reelskit.project.caption_marks import plain
from reelskit.project.workspace import WORK
from reelskit.schema import read_object

WORD_LIST = WORK / "dictionary.txt"
HUNSPELL_NAMES = {
    "cs": "cs_CZ",
    "de": "de_DE",
    "en": "en_US",
    "es": "es_ES",
    "fr": "fr_FR",
    "it": "it_IT",
    "nl": "nl_NL",
    "pl": "pl_PL",
    "pt": "pt_PT",
    "uk": "uk_UA",
}
_QUOTES = {"pl": "„”", "de": "„“", "cs": "„“", "fr": "«»", "es": "«»", "it": "«»", "uk": "«»"}
_USUAL_QUOTES = "“”"
_QUOTE_SIGNS = '"„“”«»'
_DOUBLE_SPACE = re.compile(r"\S+ {2,}\S+")
_REPEATED = re.compile(r"\b([^\W\d_]+)\s+\1\b", re.IGNORECASE)
_STRAIGHT = re.compile(r'"([^"\n]*)"')
_NOT_WORDS = re.compile(r"https?://\S+|\S+@\S+|[#@]\w+|\{ *\w+ *\}|`[^`]*`|\b\w+\.(?:com|pl|org|net|eu|io|app|dev)\S*")
_POLISH = re.compile("[ąćęłńśźż]", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class Text:
    """One text of a project, with the file and the place that a person looks for."""

    file: str
    place: str
    text: str
    language: str


@dataclass(frozen=True, slots=True)
class Finding:
    file: str
    place: str
    problem: str
    suggestion: str

    def __str__(self) -> str:
        return f"{self.file}, {self.place}: {self.problem}. Suggestion: {self.suggestion}"


def quote_pair(language: str) -> str:
    return _QUOTES.get(language, _USUAL_QUOTES)


def typing_findings(entry: Text) -> Iterator[Finding]:
    """Find what needs no dictionary: double spaces, repeated words and wrong quotation marks."""

    def found(problem: str, suggestion: str) -> Finding:
        return Finding(entry.file, entry.place, problem, suggestion)

    for match in _DOUBLE_SPACE.finditer(entry.text):
        yield found(f"double space in '{match[0]}'", f"'{' '.join(match[0].split())}'")
    for match in _REPEATED.finditer(entry.text):
        yield found(f"repeated word in '{' '.join(match[0].split())}'", f"'{match[1]}'")
    opening, closing = tuple(quote_pair(entry.language))
    for match in _STRAIGHT.finditer(entry.text):
        yield found(f"straight quotation marks in {match[0]}", f"{opening}{match[1]}{closing}")
    rest = _STRAIGHT.sub("", entry.text)
    used = "".join(sign for sign in rest if sign in _QUOTE_SIGNS)
    if used and used != (opening + closing) * (len(used) // 2):
        yield found(f"wrong or unpaired quotation marks: {' '.join(used)}", f"use {opening} and {closing} in pairs")


def known_words(file: Path) -> frozenset[str]:
    """Return the words of the shared word list, such as brand names. Lines that start with # are notes."""
    if not file.is_file():
        return frozenset()
    lines = file.read_text(encoding="utf-8-sig").splitlines()
    return frozenset(word.casefold() for line in lines if not line.startswith("#") for word in line.split())


def dictionary_findings(entries: Sequence[Text], known: frozenset[str], program: str, name: str) -> list[Finding]:
    """Ask Hunspell about every word of texts in one language, one line at a time."""
    lines = [(entry, line) for entry in entries for line in _NOT_WORDS.sub(" ", entry.text).splitlines() if line]
    if not lines:
        return []
    sent = "".join(f"^{line}\n" for _, line in lines).encode("utf-8")
    command = [program, "-a", "-i", "utf-8", "-d", name]
    result = subprocess.run(command, input=sent, capture_output=True, check=False, timeout=120)
    if result.returncode != 0:
        raise RuntimeError(f"hunspell cannot check with the dictionary {name}, is it installed?")
    answers = result.stdout.decode("utf-8", "replace").replace("\r\n", "\n").split("\n")[1:]
    found: list[Finding] = []
    index = 0
    for answer in answers:
        if not answer:
            index += 1
            continue
        if answer[0] not in "&#" or index >= len(lines):
            continue
        head, _, offered = answer.partition(":")
        word = head.split()[1]
        if word.casefold() not in known:
            entry = lines[index][0]
            best = ", ".join(offered.split(", ")[:3]).strip() or f"add it to {WORD_LIST.as_posix()} if it is right"
            found.append(Finding(entry.file, entry.place, f"unknown word '{word}'", best))
    return found


def find_hunspell() -> str | None:
    return shutil.which("hunspell")


def _strings(value: Any, place: str) -> Iterator[tuple[str, str]]:
    if isinstance(value, str):
        yield place, value
    elif isinstance(value, dict):
        for name, item in value.items():
            yield from _strings(item, f"{place} {name}".strip())
    elif isinstance(value, list):
        for number, item in enumerate(value, 1):
            yield from _strings(item, f"{place} {number}".strip())


def _scene_texts(path: Path) -> Iterator[tuple[str, str]]:
    scenes = read_object(path).get("scenes", [])
    for number, scene in enumerate(scenes if isinstance(scenes, list) else [], 1):
        if not isinstance(scene, dict):
            continue
        blocks = scene.get("texts") or [scene]
        for text_number, block in enumerate(blocks, 1):
            if isinstance(block, dict) and isinstance(text := block.get("text"), str):
                yield f"scene {number}" + (f", text {text_number}" if len(blocks) > 1 else ""), text


def _caption_texts(path: Path) -> Iterator[tuple[str, str]]:
    captions = read_object(path).get("captions", [])
    for number, caption in enumerate(captions if isinstance(captions, list) else [], 1):
        if isinstance(caption, dict) and isinstance(text := caption.get("text"), str):
            yield f"caption {number}", plain(text)


def _project_language(project: Path) -> str:
    path = project / "data" / "reel.json"
    value = json.loads(path.read_text(encoding="utf-8-sig")).get("language") if path.is_file() else None
    return str(value or "").lower()[:2]


def texts_of(project: Path, language: str | None = None) -> list[Text]:
    """Return scene texts, captions, language texts and the post text of a project.

    A file such as ``captions.en.json`` names its language. Other files have the given one, or the one in
    ``reel.json``, or are taken as Polish when they have Polish letters and as English otherwise.
    """
    data = project / "data"
    sources: list[tuple[Path, Iterator[tuple[str, str]], str]] = []
    if (film := data / "film.json").is_file():
        sources.append((film, _scene_texts(film), ""))
    for path in sorted(data.glob("captions*.json")):
        sources.append((path, _caption_texts(path), path.stem.partition(".")[2]))
    for path in sorted(data.glob("texts*.json")):
        sources.append((path, _strings(read_object(path), ""), path.stem.partition(".")[2]))
    for path in sorted(project.glob("publish*.md")):
        lines = path.read_text(encoding="utf-8-sig").splitlines()
        sources.append((path, ((f"line {number}", line) for number, line in enumerate(lines, 1)), ""))
    usual = language or _project_language(project)
    found: list[Text] = []
    for path, entries, own in sources:
        rows = [(place, text) for place, text in entries if text.strip()]
        chosen = own or usual or ("pl" if any(_POLISH.search(text) for _, text in rows) else "en")
        name = path.relative_to(project).as_posix()
        found += [Text(name, place, text, chosen.lower()[:2]) for place, text in rows]
    return found
