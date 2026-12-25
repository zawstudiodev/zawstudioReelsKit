"""Finds the pictures, videos, sounds and fonts that a film really uses."""

from __future__ import annotations

import ast
import json
import re
from collections.abc import Iterable, Iterator
from html import unescape
from pathlib import Path
from typing import NamedTuple
from urllib.parse import unquote

from reelskit.project.assets import FILE_TYPES, MANIFEST_NAME
from reelskit.schema import read_object

MEDIA_TYPES = frozenset().union(*FILE_TYPES.values()) | {
    *(".3gp", ".ac3", ".aif", ".aiff", ".bmp", ".caf", ".exr", ".glb", ".gltf", ".hdr", ".heif", ".ico", ".jfif"),
    *(".mka", ".mp2", ".mpeg", ".mpg", ".oga", ".ogv", ".opus", ".tif", ".tiff", ".ttc", ".weba", ".wma", ".wmv"),
}
PAGES = frozenset({".htm", ".html"})
WEB_TYPES = PAGES | {".css", ".js", ".mjs"}
SPEC_TYPES = frozenset({".json", ".py"})
CODE_FIELDS = ("page", "score", "composition")
_COMMENT = re.compile(r"<!--.*?-->|(?:^|(?<=[\s;{},]))/\*.*?\*/|^\s*//[^\n]*", re.DOTALL | re.MULTILINE)
_NAME_PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r'"((?:\\.|[^"\\\n])*)"',
        r"(?<!\w)'((?:\\.|[^'\\\n])*)'",
        r"`([^`]*)`",
        r"""\burl\(\s*([^"'\s)]+)""",
        r"""\b(?:href|poster|src)=([^"'\s>]+)""",
        r"""(?<![^"'\s,])([^"'\s,]++)\s+[\d.]+[wx]\b""",
    )
)
_REMOTE = re.compile(r"(?:\w{2,}:)?[/\\]{2}")


class UsedAssets(NamedTuple):
    """Files as paths from the root, or full paths outside of it, and pairs of a file and a name in it without a match.

    Such a name is an address on the internet, a part of a name that the code builds, or a missing file.
    """

    files: list[Path]
    unresolved: list[tuple[Path, str]]


def _strings(value: object) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, (dict, list)):
        for item in value.values() if isinstance(value, dict) else value:
            yield from _strings(item)


def _texts(source: Path) -> list[str]:
    """Return every text in a file that can name another file."""
    content = source.read_text(encoding="utf-8-sig", errors="replace")
    if source.suffix.lower() in WEB_TYPES:
        code = _COMMENT.sub(" ", content)
        names = [name for pattern in _NAME_PATTERNS for name in pattern.findall(code)]
        return [unquote(re.split("[?#]", unescape(name))[0]) for name in names]
    try:
        if source.suffix.lower() == ".json":
            return list(_strings(json.loads(content)))
        constants = [node.value for node in ast.walk(ast.parse(content)) if isinstance(node, ast.Constant)]
        return [value for value in constants if isinstance(value, str)]
    except (SyntaxError, ValueError) as error:
        raise ValueError(f"cannot read {source.name}: {error}") from None


def _find(name: str, source: Path, page: Path, root: Path) -> Path | None:
    """Look for a file like the engine does. A name in the local network is not opened, because that would connect."""
    if _REMOTE.match(name):
        return None
    folders = [root, source.parent] if source.suffix.lower() in SPEC_TYPES else [source.parent, page.parent, root]
    places = [folder / name for folder in folders]
    if name.startswith("/"):
        places.insert(0, root / name.lstrip("/\\"))
    return next((place.resolve() for place in places if place.is_file()), None)


def _links(texts: Iterable[str], source: Path, page: Path, root: Path) -> Iterator[tuple[str, Path | None]]:
    """Pair every text that names a media or code file with this file. Only a media file can be missing."""
    for name in dict.fromkeys(texts):
        _, dot, ending = name.rpartition(".")
        kind = dot + ending.lower()
        if kind in MEDIA_TYPES:
            yield name, _find(name, source, page, root)
        elif kind in WEB_TYPES | SPEC_TYPES and (file := _find(name, source, page, root)):
            yield name, file


def _from_root(file: Path, root: Path) -> Path:
    return file.relative_to(root) if file.is_relative_to(root) else file


def _film_strings(film: Path, root: Path) -> Iterator[str]:
    """Return the texts of the film file. Without its page an animated film would look like one that uses no files."""
    fields = read_object(film)
    for name in map(fields.get, CODE_FIELDS):
        if isinstance(name, str) and _find(name, film, film, root) is None:
            raise FileNotFoundError(
                f"{film.name}: missing file {name}. Run the command in the folder where this path starts"
            )
    return _strings(fields)


def used_assets(film: Path, root: Path) -> UsedAssets:
    """Follow ``film.json`` or ``motion.json`` to its page, styles, scripts, data and score, and list their media."""
    root, film = root.resolve(), film.resolve()
    waiting: list[tuple[Path, Path, Iterable[str]]] = [(film, film, _film_strings(film, root))]
    seen = {film}
    files: dict[Path, None] = {}
    unresolved: list[tuple[Path, str]] = []
    while waiting:
        source, page, texts = waiting.pop(0)
        for name, file in _links(texts, source, page, root):
            if file is None:
                unresolved.append((_from_root(source, root), name))
            elif file.suffix.lower() in MEDIA_TYPES:
                files[file] = None
            elif file not in seen and file.name != MANIFEST_NAME:
                seen.add(file)
                waiting.append((file, file if file.suffix.lower() in PAGES else page, _texts(file)))
    return UsedAssets([_from_root(file, root) for file in files], unresolved)
