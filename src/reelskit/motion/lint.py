from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from reelskit.schema import SpecError

ALLOW = "reels-allow"
SUFFIXES = (".html", ".htm", ".css", ".js", ".mjs", ".svg")
_SCRIPT = (".html", ".htm", ".js", ".mjs", ".svg")
_STYLE = (".html", ".htm", ".css", ".svg")
_REMOTE = r"""["'(]\s*(?:https?:)?//(?!www\.w3\.org)[\w-]+\.[^"')\s]+"""


@dataclass(frozen=True, slots=True)
class Rule:
    pattern: re.Pattern[str]
    suffixes: tuple[str, ...]
    what: str
    advice: str


def _rule(pattern: str, suffixes: tuple[str, ...], what: str, advice: str) -> Rule:
    return Rule(re.compile(pattern), suffixes, what, advice)


_SEEDED = "use random(seed) from motion.js"
_FILM_TIME = "draw from the time that update(t) gets"

RULES = (
    _rule(r"\bMath\.random\b", _SCRIPT, "Math.random() gives other numbers in another order of frames", _SEEDED),
    _rule(r"\bcrypto\.(?:getRandomValues|randomUUID)\b", _SCRIPT, "crypto gives other values in every run", _SEEDED),
    _rule(r"\bDate\.now\b", _SCRIPT, "Date.now() reads the clock of the computer", _FILM_TIME),
    _rule(r"\bnew Date\b(?!\s*\(\s*[^)\s])|(?<![\w.])Date\(\)", _SCRIPT, "the current date changes", "write the date"),
    _rule(r"\bperformance\.now\b", _SCRIPT, "performance.now() reads the clock of the computer", _FILM_TIME),
    _rule(r"\bsetTimeout\s*\(", _SCRIPT, "setTimeout() runs on the clock of the computer", _FILM_TIME),
    _rule(r"\bsetInterval\s*\(", _SCRIPT, "setInterval() runs on the clock of the computer", _FILM_TIME),
    _rule(r"\brequestAnimationFrame\s*\(", _SCRIPT, "requestAnimationFrame() follows the screen", _FILM_TIME),
    _rule(
        r"(?<![-\w.])transition(?:-duration|-delay|-property)?\s*:\s*(?!none\b)[^;}\n]*\d(?:ms|s)\b|\.style\.transition\b",
        (*_STYLE, *_SCRIPT),
        "a CSS transition is skipped",
        "use a CSS animation or tween(t, ...) from motion.js",
    ),
    _rule(
        r"\.play\(\s*\)|<(?:video|audio)\b[^>]*\bautoplay\b",
        _SCRIPT,
        "a video or sound that plays by itself does not follow the film time",
        "show a clip with clip() from motion.js and add sounds with cue()",
    ),
    _rule(
        r"<(?:animate|animateTransform|animateMotion|set)(?=[\s/>])",
        _SCRIPT,
        "an SVG animation runs on the clock of the computer",
        "set the attribute from the time that update(t) gets",
    ),
    _rule(
        r"""\bloading\s*=\s*["']?lazy\b""",
        _SCRIPT,
        "a lazy picture can be missing in a frame",
        "remove loading=lazy",
    ),
    _rule(
        r"""["'(][^"'()\n]+\.gif["')?#]""",
        (*_STYLE, *_SCRIPT),
        "an animated GIF runs on the clock of the computer",
        "use a still picture or a video clip",
    ),
    _rule(
        rf"""(?:\bsrc(?:set)?\s*=\s*|\burl\s*|\bfetch\s*|\bimport\s*|\bfrom\s+|<link\b[^>]*\bhref\s*=\s*){_REMOTE}""",
        (*_STYLE, *_SCRIPT),
        "a file from the internet can change or be missing",
        "save the file in the project and use its path",
    ),
)

_STRING = r"""(?P<keep>"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`)"""
_COMMENTS = {
    ".js": r"/\*.*?\*/|//[^\n]*",
    ".mjs": r"/\*.*?\*/|//[^\n]*",
    ".css": r"/\*.*?\*/",
    ".html": r"<!--.*?-->|/\*.*?\*/|(?<![:\"'(=\w])//[^\n]*",
}
_COMMENTS[".htm"] = _COMMENTS[".svg"] = _COMMENTS[".html"]
_LOADED = re.compile(
    r"""(?:\b(?:src|href)\s*=\s*|\bimport\s*\(?\s*|\bfrom\s+|@import\s+(?:url\()?\s*)["']([^"':?#]+\.(?:m?js|css|html?|svg))["']"""
)
_CUE = re.compile(r"(?<![\w.])(?<!function )cue\s*\(")


def without_comments(text: str, suffix: str) -> str:
    """Blank every comment and keep the line breaks, so that line numbers stay true."""
    pattern = re.compile(f"{_STRING}|{_COMMENTS[suffix]}", re.DOTALL)
    return pattern.sub(lambda found: found["keep"] or re.sub(r"[^\n]", " ", found[0]), text)


def file_findings(path: Path, name: str) -> list[str]:
    """Return the unsafe lines of one file. A comment with ``reels-allow`` in a line or above it accepts the line."""
    suffix = path.suffix.lower()
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise SpecError([f"{name} is not a UTF-8 text file"]) from error
    lines = text.splitlines()
    found = []
    for number, line in enumerate(without_comments(text, suffix).splitlines(), start=1):
        above = lines[number - 2] if number > 1 else ""
        if ALLOW in lines[number - 1] or (ALLOW in above and not without_comments(above, suffix).strip("{} \t")):
            continue
        found += [
            f"{name}:{number}: unsafe in a film: {rule.what}, {rule.advice}"
            for rule in RULES
            if suffix in rule.suffixes and rule.pattern.search(line)
        ]
    return found


def _own(path: Path, folder: Path) -> bool:
    libraries = {"node_modules", "vendor"} & set(path.relative_to(folder).parts)
    return path.suffix.lower() in SUFFIXES and not libraries and path.is_file()


def page_files(folder: Path, root: Path) -> list[Path]:
    """Return the files of the folder of a page, and the files of the project that they load from outside of it."""
    found = [path for path in sorted(folder.rglob("*")) if _own(path, folder)]
    seen = {path.resolve() for path in found}
    for path in found:
        text = without_comments(path.read_text(encoding="utf-8", errors="replace"), path.suffix.lower())
        for name in _LOADED.findall(text):
            loaded = (root / name.lstrip("/") if name.startswith("/") else path.parent / name).resolve()
            if loaded not in seen and loaded.is_relative_to(root.resolve()) and _own(loaded, root.resolve()):
                seen.add(loaded)
                found.append(loaded)
    return found


def calls_cue(folder: Path, root: Path) -> bool:
    return any(
        _CUE.search(without_comments(path.read_text(encoding="utf-8", errors="replace"), path.suffix.lower()))
        for path in page_files(folder, root)
    )


def findings(folder: Path, root: Path) -> list[str]:
    """Return the unsafe lines of every page file, with paths from the folder where reels runs."""
    found = []
    for path in page_files(folder, root):
        base = root if path.is_relative_to(root) else root.resolve()
        name = path.relative_to(base) if path.is_relative_to(base) else path
        found += file_findings(path, name.as_posix())
    return found
