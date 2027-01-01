"""Tokens of a source file for the ``code()`` block of an animated film, prepared before the render."""

from __future__ import annotations

import importlib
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
_KINDS = (
    ("Token.Comment", "comment"),
    ("Token.Literal.String", "string"),
    ("Token.Name.Tag", "string"),
    ("Token.Literal.Number", "number"),
    ("Token.Keyword", "keyword"),
    ("Token.Operator.Word", "keyword"),
    ("Token.Name.Builtin.Pseudo", "name"),
    ("Token.Name.Builtin", "call"),
    ("Token.Name.Function", "call"),
    ("Token.Name.Class", "call"),
    ("Token.Punctuation", "punct"),
    ("Token.Operator", "punct"),
)
_WHOLE = frozenset({"comment", "string"})
_PIECE = re.compile(r"\s+|\w+|[^\w\s]")

Token = tuple[str, str]


def highlighter(language: str) -> Any:
    """Return the lexer of Pygments for a language, or None without the ``code`` extra."""
    try:
        lexers: Any = importlib.import_module("pygments.lexers")
    except ImportError:
        return None
    return lexers.get_lexer_by_name(language, stripnl=False, ensurenl=False)


def _colored(text: str, language: str) -> Iterator[Token]:
    """Yield the tokens of the highlighter, with the pieces of one string or comment joined."""
    lexer = highlighter(language)
    if lexer is None:
        yield text, "name"
        return
    held, held_kind = "", ""
    for found, value in lexer.get_tokens(text):
        kind = next((kind for prefix, kind in _KINDS if str(found).startswith(prefix)), "name")
        if held and (kind != held_kind or kind not in _WHOLE):
            yield held, held_kind
            held = ""
        held, held_kind = held + value, kind
    if held:
        yield held, held_kind


def tokenize(text: str, language: str) -> Iterator[Token]:
    """Yield (text, kind) pairs that together give the whole text back.

    Strings, comments, numbers and keywords stay whole. Other text is split into words and single marks, so a change
    between two versions moves each of them on its own, also without colors.
    """
    colored = language != "text" and highlighter(language) is not None
    end = 0
    for value, kind in _colored(text, language):
        end += len(value)
        if kind not in ("name", "punct"):
            yield value, kind
            continue
        for piece in _PIECE.finditer(value):
            word = piece.group()
            after = text[end - len(value) + piece.end() :]
            called = colored and kind == "name" and word[0].isidentifier() and after.startswith("(")
            yield word, "call" if called else kind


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
