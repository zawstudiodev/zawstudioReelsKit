"""Words of a text that no Hunspell dictionary and no own list of the user knows."""

from __future__ import annotations

import importlib.util
import os
import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from difflib import get_close_matches
from functools import cache
from pathlib import Path
from typing import Any, Protocol

from reelskit.motion.render import packages_fix
from reelskit.project.typography import HIDDEN, Finding
from reelskit.project.workspace import WORK
from reelskit.schema import SpecError

FOLDER = WORK / "dictionaries"
OWN_WORDS = WORK / "dictionary.txt"
SYSTEM_FOLDER = Path("/usr/share/hunspell")
USUAL_FILES = {"en": "en_US"}
MAX_SUGGESTIONS = 3
SOURCE = "https://github.com/LibreOffice/dictionaries"
_LANGUAGE = re.compile(r"[a-z]{2,3}(?:[-_][A-Za-z]{2,8})*")
_WORD = re.compile(r"\w+(?:['\u2019-]\w+)*")
_NO_WORDS = re.compile(
    r"`[^`\n]*`"
    r"|</?[a-zA-Z][^>\n]*>"
    r"|\S*(?:://|@)\S*"
    r"|(?<!\w)#\w+"
    r"|(?<!\w):[\w-]+:(?!\w)"
    r"|(?:[\w-]+\.)+[a-z]{2,}\b(?:/\S*)?"
)


def language_problems(languages: object, source: str = "languages") -> list[str]:
    if not isinstance(languages, list) or not all(isinstance(code, str) for code in languages):
        return [f'{source} must be a list of codes, such as ["pl", "en"]']
    wrong = [code for code in languages if not _LANGUAGE.fullmatch(code)]
    return [f"{source}: unknown code '{code}', write one such as pl or en-GB" for code in wrong]


class Dictionary(Protocol):
    def knows(self, word: str) -> bool: ...

    def suggest(self, word: str) -> Sequence[str]: ...


class HunspellDictionary:
    """A ``.dic`` file with its ``.aff`` file. A word with letters that their encoding does not have is not in it."""

    def __init__(self, file: Path) -> None:
        from hunspell import Hunspell

        self._words: Any = Hunspell(file.stem, hunspell_data_dir=str(file.parent), system_encoding="UTF-8")

    def knows(self, word: str) -> bool:
        try:
            return bool(self._words.spell(word))
        except UnicodeEncodeError:
            return False

    def suggest(self, word: str) -> Sequence[str]:
        try:
            return tuple(self._words.suggest(word))
        except UnicodeEncodeError:
            return ()


def _dictionaries_in(folder: Path) -> dict[str, Path]:
    files = sorted(folder.glob("*.dic"))
    return {file.stem.replace("-", "_"): file for file in files if file.with_suffix(".aff").is_file()}


def find_dictionary(language: str, root: Path) -> Path | None:
    """Look for a language such as ``pl`` or ``en-GB`` in the folder of the user and then where Hunspell looks."""
    name = language.replace("-", "_")
    own = [Path(folder) for folder in os.environ.get("DICPATH", "").split(os.pathsep) if folder]
    for folder in (root / FOLDER, *own, SYSTEM_FOLDER):
        files = _dictionaries_in(folder)
        others = (option for option in files if option.startswith(f"{name}_"))
        for option in (name, USUAL_FILES.get(name, f"{name}_{name.upper()}"), *others):
            if option in files:
                return files[option]
    return None


def open_dictionaries(languages: Iterable[str], root: Path) -> tuple[dict[str, Dictionary], list[str]]:
    """Return the dictionary of each language, and what is missing to check the other ones."""
    files = {language: find_dictionary(language, root) for language in languages}
    problems = [
        f"no {language} dictionary: save its .dic and .aff file in {FOLDER.as_posix()}, for example from {SOURCE}"
        for language, file in files.items()
        if file is None
    ]
    if files and importlib.util.find_spec("hunspell") is None:
        return {}, [*problems, f"missing packages: chunspell. Run: {packages_fix('spell')}"]
    return {language: HunspellDictionary(file) for language, file in files.items() if file}, problems


class OwnWords:
    """Names and special words of the user. One in small letters is also right with capital ones."""

    def __init__(self, entries: Iterable[str]) -> None:
        self._entries = {entry.casefold(): entry for entry in entries}
        rules = "|".join(map(self._rule, sorted(self._entries.values(), key=len, reverse=True)))
        self._rules = re.compile(rf"(?<!\w)(?:{rules})(?!\w)" if rules else r"(?!)")

    @staticmethod
    def _rule(entry: str) -> str:
        written, capital = (r"\s+".join(map(re.escape, text.split())) for text in (entry, entry.upper()))
        return f"(?i:{written})" if entry == entry.lower() else f"{written}|{capital}"

    def accepts(self, text: str) -> bool:
        return self._rules.fullmatch(text) is not None

    def hide(self, text: str) -> str:
        """Replace the words of the user. All other characters keep their place."""
        return self._rules.sub(lambda found: HIDDEN * len(found[0]), text)

    def similar(self, word: str) -> list[str]:
        return [self._entries[name] for name in get_close_matches(word.casefold(), self._entries, n=1, cutoff=0.8)]


def read_own_words(root: Path) -> OwnWords:
    """Read one word, name or phrase from each line. An empty line and a line with ``#`` at its start do not count."""
    try:
        lines = (root / OWN_WORDS).read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        lines = []
    except UnicodeDecodeError:
        raise SpecError([f"{OWN_WORDS.as_posix()}: is not saved as UTF-8, save it with the UTF-8 encoding"]) from None
    return OwnWords(line.strip() for line in lines if line.strip() and not line.startswith("#"))


class Speller:
    """Checks words with every dictionary, because a film in one language often has words of another one."""

    def __init__(self, languages: Sequence[str], dictionaries: Mapping[str, Dictionary], own: OwnWords) -> None:
        self._languages = languages
        self._dictionaries = dictionaries
        self._own = own
        self._knows = cache(self._look_up)

    def _look_up(self, language: str, word: str) -> bool:
        """Accept a word with a hyphen also when each of its parts is a word."""
        forms = {word, word.replace("\u2019", "'")}
        dictionary = self._dictionaries[language]
        if any(map(dictionary.knows, forms)):
            return True
        parts = word.split("-")
        return len(parts) > 1 and all(map(dictionary.knows, parts))

    def _words(self, text: str) -> Iterator[re.Match[str]]:
        """Return the words that a dictionary can have: no addresses, tags, numbers and single letters."""
        rest = self._own.hide(_NO_WORDS.sub(lambda found: HIDDEN * len(found[0]), text))
        for found in _WORD.finditer(rest):
            if len(found[0]) > 1 and not any(letter.isdigit() or letter == "_" for letter in found[0]):
                yield found

    def _by_language(self, text: str) -> list[str]:
        """Return the languages, first the one that has the most words of the text."""
        words = [found[0] for found in self._words(text)]
        known = {language: sum(self._knows(language, word) for word in words) for language in self._dictionaries}
        return sorted(known, key=lambda language: -known[language])

    def language_of(self, text: str) -> str | None:
        """Return None when the text can be in a language whose dictionary is missing."""
        if len(self._languages) == 1:
            return self._languages[0]
        complete = self._languages and len(self._dictionaries) == len(self._languages)
        return self._by_language(text)[0] if complete else None

    def _suggest(self, word: str, languages: Sequence[str]) -> tuple[str, ...]:
        """Ask the first language that has an answer, because the other ones only guess a foreign word."""
        answers = (self._dictionaries[language].suggest(word) for language in languages)
        found = [*self._own.similar(word), *next(filter(None, answers), ())]
        return tuple(dict.fromkeys(found))[:MAX_SUGGESTIONS]

    def unknown_words(self, text: str) -> Iterator[Finding]:
        for found in self._words(text) if self._dictionaries else ():
            if not any(self._knows(language, found[0]) for language in self._dictionaries):
                suggestions = self._suggest(found[0], self._by_language(text))
                yield Finding("word", found.start(), found[0], suggestions)
