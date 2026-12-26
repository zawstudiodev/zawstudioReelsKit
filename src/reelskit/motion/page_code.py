"""Splits a film page into scripts, styles and tags, without its comments and with every line in its place."""

from __future__ import annotations

import re
from bisect import bisect
from collections.abc import Iterable, Iterator
from typing import NamedTuple

ALLOW = "reels-ok"
SCRIPT_TYPES = frozenset({".js", ".mjs"})
STYLE_TYPE = ".css"
_TOKEN = re.compile(
    r"""(?P<comment>//[^\n]*|/\*.*?(?:\*/|\Z))
    |(?P<text>"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')
    |(?P<pattern>/(?![/*])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\[\n])+/\w*)
    |(?P<sign>[`{}])""",
    re.DOTALL | re.VERBOSE,
)
_TEMPLATE = re.compile(r"(?:\\.|\$(?!\{)|[^`\\$])*", re.DOTALL)
_BEFORE_A_DIVISION = re.compile(
    r"(?:[)\]}\"'`]|(?<![\w$])(?!(?:return|typeof|case|in|of|delete|void|throw|new|else|do|await|yield)\s*$)[\w$]+)\s*$"
)
_NEAR = 80
_STYLE_COMMENT = re.compile(r"/\*.*?(?:\*/|\Z)", re.DOTALL)
_PAGE_PART = re.compile(
    r"""<!--.*?(?:-->|\Z)
    |<script\b(?P<kind>[^>]*)>(?P<script>.*?)(?:</script|\Z)
    |<style\b[^>]*>(?P<style>.*?)(?:</style|\Z)
    |\sstyle\s*=\s*(?:"(?P<double>[^"]*)"|'(?P<single>[^']*)')""",
    re.DOTALL | re.VERBOSE | re.IGNORECASE,
)
_OTHER_SCRIPT = re.compile(
    r"""\btype\s*=\s*["']?(?!module\b|(?:text|application)/javascript\b)[\w/+-]+""", re.IGNORECASE
)
_VISIBLE = re.compile(r"[^\n]")

type Part = tuple[int, int]


class PageCode(NamedTuple):
    """Views of one file, all as long as the file. A view holds spaces where the file has something else.

    ``script`` has no texts in quotes, ``style`` and ``imports`` hold the style sheets and the import maps, and
    ``text`` everything but the comments. ``allowed`` has the lines that a comment with ``reels-ok`` accepts.
    """

    script: str
    style: str
    imports: str
    text: str
    allowed: frozenset[int]


class _Script:
    """Walks through JavaScript once and collects its comments and the inside of its texts."""

    def __init__(self, code: str) -> None:
        self.comments: list[Part] = []
        self.texts: list[Part] = []
        self._code = code
        self._braces: list[int] = []
        position = 0
        while found := _TOKEN.search(code, position):
            position = self._after(found)

    def _after(self, found: re.Match[str]) -> int:
        """Note one token and return the place where the next one can start."""
        start, end = found.span()
        if found["comment"]:
            self.comments.append((start, end))
        elif found["text"]:
            self.texts.append((start + 1, end - 1))
        elif found["pattern"]:
            if _BEFORE_A_DIVISION.search(self._code[max(0, start - _NEAR) : start]):
                return start + 1
            self.texts.append((start + 1, self._code.rindex("/", start, end)))
        else:
            return self._sign(found["sign"], end)
        return end

    def _sign(self, sign: str, end: int) -> int:
        """Follow the braces, because the end of ``${ }`` leads back into the text of its template."""
        if sign == "`":
            return self._template(end)
        if self._braces:
            self._braces[-1] += 1 if sign == "{" else -1
            if self._braces[-1] == 0:
                self._braces.pop()
                return self._template(end)
        return end

    def _template(self, start: int) -> int:
        found = _TEMPLATE.match(self._code, start)
        end = found.end() if found else start
        self.texts.append((start, end))
        if self._code.startswith("${", end):
            self._braces.append(1)
            return end + 2
        return end + 1


def _blank(content: str, parts: Iterable[Part]) -> str:
    pieces: list[str] = []
    done = 0
    for start, end in sorted(parts):
        pieces += content[done:start], _VISIBLE.sub(" ", content[start:end])
        done = max(done, end)
    return "".join([*pieces, content[done:]])


def _only(content: str, parts: Iterable[Part]) -> str:
    ends = [0, *(place for part in sorted(parts) for place in part), len(content)]
    return _blank(content, zip(ends[::2], ends[1::2], strict=True))


def _page_parts(content: str) -> Iterator[tuple[str, Part]]:
    for found in _PAGE_PART.finditer(content):
        if found["script"] is not None:
            kind = _OTHER_SCRIPT.search(found["kind"])
            name = "script" if kind is None else "imports" if "importmap" in kind[0].lower() else "other"
            yield name, found.span("script")
        elif group := next((name for name in ("style", "double", "single") if found[name] is not None), None):
            yield "style", found.span(group)
        else:
            yield "comment", found.span()


def _moved(parts: Iterable[Part], start: int) -> list[Part]:
    return [(first + start, last + start) for first, last in parts]


def _allowed_lines(content: str, text: str) -> frozenset[int]:
    """Return the lines with the comment, or the next line with code when the comment has a line of its own."""
    lines = text.split("\n")
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line) + 1)
    filled = [number for number, line in enumerate(lines, 1) if line.strip()]
    marks = [found.start() for found in re.finditer(ALLOW, content) if text[found.start()].isspace()]
    places = [bisect(filled, bisect(starts, mark) - 1) for mark in marks]
    return frozenset(filled[place] for place in places if place < len(filled))


def read_code(content: str, kind: str) -> PageCode:
    """Split a file by its type. Everything that is no script and no style sheet is read as a page."""
    whole = (0, len(content))
    if kind in SCRIPT_TYPES or kind == STYLE_TYPE:
        found = [("style" if kind == STYLE_TYPE else "script", whole)]
    else:
        found = list(_page_parts(content))
    comments, texts = [part for name, part in found if name in ("comment", "other")], []
    for name, (start, end) in found:
        if name == "script":
            script = _Script(content[start:end])
            comments += _moved(script.comments, start)
            texts += _moved(script.texts, start)
        elif name == "style":
            comments += _moved((match.span() for match in _STYLE_COMMENT.finditer(content[start:end])), start)
    text = _blank(content, comments)
    views = {view: [part for name, part in found if name == view] for view in ("script", "style", "imports")}
    return PageCode(
        _only(_blank(text, texts), views["script"]),
        _only(text, views["style"]),
        _only(text, views["imports"]),
        text,
        _allowed_lines(content, text),
    )
