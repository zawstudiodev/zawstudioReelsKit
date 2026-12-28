"""One film in several languages: ``data/texts.<language>.json`` and ``data/captions.<language>.json``."""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any

from reelskit.delivery.settings import read_json
from reelskit.project import params
from reelskit.schema import SpecError, read_object

CODE = re.compile(r"[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})?")
_chosen: ContextVar[tuple[str, ...]] = ContextVar("languages", default=())


@contextmanager
def chosen(*languages: str | None) -> Iterator[None]:
    """Make every film that is read inside use these languages: the first one, and a second one on screen with it."""
    codes = tuple(code for code in languages if code)
    for code in codes:
        if not CODE.fullmatch(code):
            raise ValueError(f"write a language as a code such as en, pl or pt-BR, not '{code}'")
    token = _chosen.set(codes)
    try:
        yield
    finally:
        _chosen.reset(token)


def current() -> tuple[str, ...]:
    return _chosen.get()


def available(folder: Path) -> list[str]:
    """Return the languages that have texts or captions in the data folder of a project."""
    found = {
        path.name.split(".")[1]
        for kind in ("texts", "captions")
        for path in folder.glob(f"{kind}.*.json")
        if len(path.name.split(".")) == 3 and CODE.fullmatch(path.name.split(".")[1])
    }
    return sorted(found)


def _texts_file(folder: Path, language: str) -> Path:
    return folder / f"texts.{language}.json"


def _read(path: Path) -> dict[str, str]:
    data = read_object(path)
    if wrong := [f"{path.name}: {key} must be text" for key, value in data.items() if not isinstance(value, str)]:
        raise SpecError(wrong)
    return data


def _keys(folder: Path) -> list[str]:
    return sorted({key for language in available(folder) for key in _optional(_texts_file(folder, language))})


def _optional(path: Path) -> dict[str, str]:
    return _read(path) if path.is_file() else {}


def missing(folder: Path, language: str) -> list[str]:
    """Name every text and captions file that a language lacks and another one has."""
    file = _texts_file(folder, language)
    texts = _optional(file)
    found = [f"{file.name}: missing translation '{key}'" for key in _keys(folder) if not texts.get(key, "").strip()]
    captions = f"captions.{language}.json"
    if any(folder.glob("captions.*.json")) and not (folder / captions).is_file():
        found.append(f"{captions}: missing file")
    return found


def _default(folder: Path) -> tuple[str, ...]:
    """Return the language of ``reel.json`` when the project has a file for it."""
    code = read_json(folder / "reel.json").get("language")
    return (code,) if isinstance(code, str) and code in available(folder) else ()


def texts(folder: Path, values: Mapping[str, params.Value]) -> dict[str, params.Value]:
    """Return the values of the parameters together with the texts of the chosen language."""
    languages = current() or _default(folder)
    if not languages:
        if any(folder.glob("texts.*.json")):
            names = ", ".join(available(folder))
            raise SpecError([f"choose a language with --language or `language` in reel.json, there are: {names}"])
        return dict(values)
    keys = _keys(folder)
    if absent := [code for code in languages if code not in available(folder)]:
        raise SpecError([f"there is no texts.{code}.json or captions.{code}.json in {folder}" for code in absent])
    if lacking := [problem for code in languages for problem in missing(folder, code) if "translation" in problem]:
        raise SpecError(lacking)
    if clashes := [key for key in keys if key in values]:
        raise SpecError([f"'{key}' is a parameter of the film and a text of a language, rename one" for key in clashes])
    found = [_optional(_texts_file(folder, code)) for code in languages]

    def filled(text: str) -> str:
        return params._MARK.sub(lambda mark: params.as_text(values[mark[1]]) if mark[1] in values else mark[0], text)

    joined = {key: "\n".join(dict.fromkeys(filled(entry[key]) for entry in found)) for key in keys}
    return dict(values) | joined


def captions(film: dict[str, Any], folder: Path) -> dict[str, Any]:
    """Point the captions of a text film to the file of the first language."""
    languages = current() or _default(folder)
    style = film.get("captions")
    if not languages or not isinstance(style, dict) or not isinstance(style.get("file"), str):
        return film
    file = Path(style["file"])
    own = file.with_name(f"{file.stem}.{languages[0]}{file.suffix}")
    if not own.is_file():
        if current():
            raise SpecError([f"{own.as_posix()}: missing file"])
        return film
    return film | {"captions": style | {"file": own.as_posix()}}
