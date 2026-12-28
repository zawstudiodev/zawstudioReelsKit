"""Tokens of a source file for the ``code()`` block of an animated film, prepared before the render."""

from __future__ import annotations

import builtins
import keyword
import re
from collections.abc import Iterator
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from reelskit.standards import CODE_CHARACTER_WIDTH, CODE_WIDTH, MAX_CODE_TEXT_SIZE, MIN_VIEW_TEXT_SIZE

SUFFIXES = {
    ".py": "python",
    ".js": "javascript",
    ".mjs": "javascript",
    ".jsx": "javascript",
    ".ts": "javascript",
    ".tsx": "javascript",
    ".json": "json",
}
_JS = (
    "as async await break case catch class const continue default delete do else enum export extends false finally for "
    "from function if implements import in instanceof interface let new null of return static super switch this throw "
    "true try type typeof undefined var void while yield"
)
_KEYWORDS = {
    "python": frozenset(keyword.kwlist) | {"match", "case", "type"},
    "javascript": frozenset(_JS.split()),
    "json": frozenset({"true", "false", "null"}),
    "text": frozenset[str](),
}
_BUILTINS = frozenset(name for name in dir(builtins) if not name.startswith("_"))
_QUOTED = r""""(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'"""
_COMMENTS = {"python": r"\#[^\n]*", "javascript": r"//[^\n]*|/\*[\s\S]*?\*/", "json": r"(?!)", "text": r"(?!)"}
_STRINGS = {
    "python": rf"""(?:\b[rRbBuUfFtT]{{1,2}})?(?:\"\"\"[\s\S]*?\"\"\"|'''[\s\S]*?'''|{_QUOTED})""",
    "javascript": rf"""`(?:\\.|[^`\\])*`|{_QUOTED}""",
    "json": _QUOTED,
    "text": _QUOTED,
}

Token = tuple[str, str]


def _pattern(language: str) -> re.Pattern[str]:
    return re.compile(
        rf"(?P<comment>{_COMMENTS[language]})|(?P<string>{_STRINGS[language]})"
        r"|(?P<number>\b\d[\w.]*)|(?P<name>[^\W\d]\w*)|(?P<space>\s+)|(?P<punct>[^\w\s])"
    )


def tokenize(text: str, language: str) -> Iterator[Token]:
    """Yield (text, kind) pairs that together give the whole text back."""
    for found in _pattern(language).finditer(text):
        kind, value = found.lastgroup or "punct", found.group()
        if kind == "name":
            if value in _KEYWORDS[language]:
                kind = "keyword"
            elif text[found.end() :].startswith("(") or (language == "python" and value in _BUILTINS):
                kind = "call"
        yield value, kind


def parse_lines(value: str | None) -> tuple[int, int] | None:
    if value is None:
        return None
    found = re.fullmatch(r"(\d+)(?:-(\d+))?", value)
    first, last = (int(found[1]), int(found[2] or found[1])) if found else (0, 0)
    if not 1 <= first <= last:
        raise ValueError(f"--lines takes a line or a range from 1, such as 10-24, not '{value}'")
    return first, last


def read_tokens(path: Path, lines: tuple[int, int] | None, language: str) -> list[list[Any]]:
    """Return [line, column, text, kind] of every visible token of the chosen lines, without the shared indent."""
    text = path.read_text(encoding="utf-8-sig").expandtabs(4)
    total = len(text.splitlines())
    first, last = lines or (1, total)
    if last > total or not total:
        raise ValueError(f"{path.name} has {total} lines, --lines asks for {first}-{last}")
    found: list[list[Any]] = []
    line, column = 1, 0
    for value, kind in tokenize(text, language):
        for index, part in enumerate(value.split("\n")):
            if index:
                line, column = line + 1, 0
            if part.strip() and first <= line <= last:
                lead = len(part) - len(part.lstrip())
                found.append([line - first, column + lead, part.strip(), kind])
            column += len(part)
    indent = min((token[1] for token in found), default=0)
    return [[row, column - indent, value, kind] for row, column, value, kind in found]


def shared_ids(old: list[list[Any]], new: list[list[Any]]) -> list[int]:
    """Give each new token the number of the old token that it continues, or a number of its own."""
    ids = list(range(len(old), len(old) + len(new)))
    matcher = SequenceMatcher(a=[token[2] for token in old], b=[token[2] for token in new], autojunk=False)
    for block in matcher.get_matching_blocks():
        ids[block.b : block.b + block.size] = range(block.a, block.a + block.size)
    return ids


def document(versions: list[list[list[Any]]]) -> dict[str, Any]:
    """Build the data of the block from one version, or from an old and a new one."""
    tokens = [token for version in versions for token in version]
    if not tokens:
        raise ValueError("the chosen lines hold no code")
    columns = max(column + len(value) for _, column, value, _ in tokens)
    size = min(MAX_CODE_TEXT_SIZE, max(MIN_VIEW_TEXT_SIZE, int(CODE_WIDTH / (columns * CODE_CHARACTER_WIDTH))))
    numbers = [list(range(len(versions[0])))]
    if len(versions) > 1:
        numbers.append(shared_ids(versions[0], versions[1]))
    shown = [
        {
            "lines": max((token[0] for token in version), default=0) + 1,
            "tokens": [[number, *token] for number, token in zip(ids, version, strict=True)],
        }
        for ids, version in zip(numbers, versions, strict=True)
    ]
    return {"columns": columns, "size": size, "width": CODE_WIDTH, "versions": shown}
