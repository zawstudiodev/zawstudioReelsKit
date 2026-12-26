"""Finds code in a film page that depends on the clock, on chance or on the internet instead of the time of the film."""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Literal, NamedTuple
from urllib.parse import urlsplit

from reelskit.motion.page_code import PageCode, read_code
from reelskit.motion.spec import MotionSpec
from reelskit.project.used_assets import DRAWING, PAGES, WEB_TYPES, linked_files

LIBRARY_FOLDERS = frozenset({"lib", "libs", "node_modules", "vendor"})
_ADDRESS = r"(?P<address>(?:https?:|wss?:)?//[\w\[][^\s\"'`)<>]*)"
_NOT_A_MEMBER = r"(?<![\w$.])(?:(?:window|globalThis|self)\s*\.\s*)?"

type View = Literal["script", "style", "imports", "text"]


class Rule(NamedTuple):
    name: str
    view: View
    pattern: re.Pattern[str]
    advice: str


class Finding(NamedTuple):
    file: str
    line: int
    rule: str
    code: str
    advice: str

    def __str__(self) -> str:
        return f"{self.file}:{self.line}: {self.code} {self.advice}"


class PageReport(NamedTuple):
    """Findings of the page of a film, the files that were read and the libraries that were left out."""

    findings: list[Finding]
    files: list[str]
    libraries: list[str]


def _rule(name: str, view: View, pattern: str, advice: str) -> Rule:
    return Rule(name, view, re.compile(pattern, re.IGNORECASE if view == "text" else 0), advice)


_REAL_TIME = "runs in real time and not in the time of the film"
_TWEEN = f"{_REAL_TIME}, use tween(t, at, duration) from motion.js"
RULES = (
    _rule(
        "random",
        "script",
        r"\bMath\s*\.\s*random\b|\bcrypto\s*\.\s*(?:getRandomValues|randomUUID)\b",
        "does not belong to a moment of the film, use random(seed) from motion.js",
    ),
    _rule(
        "clock",
        "script",
        (
            rf"{_NOT_A_MEMBER}(?:Date\s*\.\s*now\b|new\s+Date\b(?!\s*\(\s*[^\s)]|\s*[\w$.])|Date\s*\(\s*\)"
            r"|performance\s*\.\s*(?:now|timeOrigin)\b)|\bdocument\s*\.\s*timeline\b"
        ),
        "reads the clock of the computer, use the time t of update(t)",
    ),
    _rule(
        "timer",
        "script",
        rf"{_NOT_A_MEMBER}(?:setTimeout|setInterval)\b(?=\s*\()",
        "waits in real time, compare the time t of update(t) with a second of the film",
    ),
    _rule(
        "frame-callback",
        "script",
        r"\brequest(?:AnimationFrame|IdleCallback|VideoFrameCallback)\b(?=\s*\()",
        "is called by the browser and not by the film, draw in update(t)",
    ),
    _rule("web-animation", "script", r"\.\s*animate(?=\s*\()", _TWEEN),
    _rule(
        "playback",
        "script",
        r"\.\s*play(?=\s*\(\s*\))|\bnew\s+Audio\b",
        f"{_REAL_TIME}, use clip(parent, file) from motion.js for a video and score.py for a sound",
    ),
    _rule(
        "media-element",
        "text",
        (r"(?:<|\bcreateElement\s*\(\s*[\"'`]|\bel\s*\(\s*[^,()]+,\s*[\"'`])(?P<tag>video|audio)\b"),
        f"{_REAL_TIME}, use clip(parent, file) from motion.js for a video and score.py for a sound",
    ),
    _rule("css-transition", "style", r"(?<![\w-])transition(?:-duration)?\s*:(?!\s*(?:none|unset|initial)\b)", _TWEEN),
    _rule(
        "css-animation",
        "style",
        r"(?<![\w-])animation(?:-name)?\s*:(?!\s*(?:none|unset|initial)\b)|@(?:-webkit-)?keyframes\b",
        _TWEEN,
    ),
    _rule(
        "script-style",
        "text",
        (
            r"\.\s*style\s*\.\s*(?:transition|animation)(?:Duration|Name)?(?=\s*=(?!=|\s*[\"'`](?:none\b|[\"'`])))"
            r"|(?<![\w-])(?:transition|animation)(?:-?duration)?(?=\s*[\"']?\s*:\s*[\"'`]?[^;:\"'`\n{}]*?[\d.]m?s\b)"
        ),
        _TWEEN,
    ),
    _rule("moving-tag", "text", r"<(?P<tag>animate(?:Motion|Transform)?|marquee|set)\b(?=[\s/>])", _TWEEN),
    _rule(
        "lazy-loading",
        "text",
        r"\bloading\s*=\s*[\"'`]?lazy\b",
        "leaves the choice of the moment to the browser, delete it so that the picture is there from the first frame",
    ),
    _rule(
        "internet",
        "text",
        (
            rf"(?:(?<![\w-])(?:src|srcset|poster)\s*=\s*[\"'`]?|<(?:link|image|use|script)\b[^>]*?\bhref\s*=\s*[\"']?"
            rf"|\burl\(\s*[\"']?|@import\s+[\"']|\b(?:fetch|import|importScripts|Request|WebSocket|EventSource)\s*\(\s*[\"'`]"
            rf"|\b(?:from|import)\s*[\"']){_ADDRESS}"
        ),
        "comes from the internet and can change or be missing, save it next to the film page",
    ),
    _rule(
        "internet",
        "imports",
        rf"\"\s*:\s*\"{_ADDRESS}",
        "comes from the internet and can change or be missing, save it next to the film page",
    ),
)


def _in_a_library(file: Path) -> bool:
    return file.name.lower().endswith(".min.js") or not LIBRARY_FOLDERS.isdisjoint(map(str.lower, file.parts[:-1]))


def _is_allowed(address: str | None, origins: tuple[str, ...]) -> bool:
    if address is None:
        return False
    place = urlsplit(address)
    return any(place.netloc.lower() == urlsplit(origin).netloc.lower() for origin in origins)


def _name(found: re.Match[str]) -> str:
    """Name what was found as it stands in the file, without quotes and the spaces around its signs."""
    groups = found.groupdict()
    if tag := groups.get("tag"):
        return f"<{tag}>"
    text = re.sub(r"\s*([.(:=])\s*", r"\1", " ".join(found[0].split()))
    return groups.get("address") or re.sub(r"^\.|[\"'`]|:$", "", text)


def _look(name: str, code: PageCode, origins: tuple[str, ...]) -> Iterator[tuple[int, Finding]]:
    """Yield everything that fits a pattern, with its place in the file."""
    for rule in RULES:
        view: str = getattr(code, rule.view)
        for found in rule.pattern.finditer(view):
            place = found.start("address") if "address" in rule.pattern.groupindex else found.start()
            line = view.count("\n", 0, place) + 1
            if line not in code.allowed and not _is_allowed(found.groupdict().get("address"), origins):
                yield place, Finding(name, line, rule.name, _name(found), rule.advice)


def _findings(name: str, code: PageCode, origins: tuple[str, ...]) -> list[Finding]:
    """Return the findings in order. A line gets one for each advice, also when several patterns fit it."""
    found: dict[tuple[int, str], tuple[int, Finding]] = {}
    for place, finding in _look(name, code, origins):
        found.setdefault((finding.line, finding.advice), (place, finding))
    return [finding for _, finding in sorted(found.values())]


def page_files(page: str, root: Path) -> list[Path]:
    """Return the page and every script, style sheet, page and drawing that it loads, as paths from the root."""
    start = (root / page).resolve()
    kinds = WEB_TYPES | {DRAWING}
    found = {start, *(file.resolve() for file in linked_files([start], root.resolve()))}
    files = {file for file in found if file == start or file.suffix.lower() in kinds}
    home = root.resolve()
    return sorted(file.relative_to(home) if file.is_relative_to(home) else file for file in files)


def look_at_page(spec: MotionSpec, root: Path) -> PageReport:
    """Read the code of the film page. A library is only named, because its own loop may never run in the film."""
    findings: list[Finding] = []
    files, libraries = [], []
    for file in page_files(spec.page, root):
        name = file.as_posix()
        if _in_a_library(file):
            libraries.append(name)
            continue
        files.append(name)
        kind = file.suffix.lower()
        code = read_code((root / file).read_text(encoding="utf-8-sig", errors="replace"), "" if kind in PAGES else kind)
        findings += _findings(name, code, spec.allow_network)
    return PageReport(findings, files, libraries)
