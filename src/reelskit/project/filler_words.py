"""The filler words of a language: those of the kit and those in ``data/fillers.json`` of a project."""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from reelskit.schema import SpecError, read_object
from reelskit.sound.fillers import WORDS, plain

FILE_NAME = "fillers.json"
EXAMPLE = '{"en": ["like", "you know"]}'


def _problems(lists: dict[str, Any]) -> Iterator[str]:
    for language, words in lists.items():
        if not re.fullmatch("[a-z]{2,3}", language):
            yield f"{FILE_NAME}: '{language}' is not a language code such as en or pl"
        elif not isinstance(words, list) or not all(isinstance(word, str) and plain(word) for word in words):
            yield f"{FILE_NAME}: {language} must be a list of words, for example {EXAMPLE}"


def load(project_dir: Path, language: str) -> tuple[str, ...]:
    path = project_dir / "data" / FILE_NAME
    lists = read_object(path) if path.is_file() else {}
    if problems := list(_problems(lists)):
        raise SpecError(problems)
    return tuple(dict.fromkeys((*WORDS.get(language, ()), *lists.get(language, ()))))
