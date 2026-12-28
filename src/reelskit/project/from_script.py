"""A text film from a plain Markdown script: one scene for each heading or paragraph."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from math import ceil
from pathlib import Path
from typing import Any

from reelskit.delivery.profiles import AUTO, PLATFORMS, VERTICAL
from reelskit.film.font import Font, readable_font
from reelskit.film.layout import TextBlock, line_widths
from reelskit.project import theme
from reelskit.project.captions import Caption, reading_speed
from reelskit.project.config import default_config
from reelskit.project.design_tokens import FONT
from reelskit.project.scaffold import new_project, write_brief, write_json
from reelskit.project.workspace import ASSETS
from reelskit.standards import (
    LAYOUT_SIZE,
    MAX_DURATION_S,
    MIN_DURATION_S,
    MIN_SCRIPT_SCENE_S,
    SCRIPT_HEADING_SIZE,
    SCRIPT_TEXT_SIZE,
)

NO_FONT = f"{ASSETS.as_posix()}/fonts/your-font.ttf"
_BACKGROUND = "#101418"
_LEFT_OUT = re.compile(r"\A---\n.*?\n---\n|<!--.*?-->|^(```|~~~).*?^\1[^\n]*$", re.DOTALL | re.MULTILINE)
_HEADING = re.compile(r"^#{1,6}\s+(.*?)(?:\s+#+)?$")
_ITEM = re.compile(r"^(?:[-*+]|\d{1,3}[.)])\s+")
_RULE = re.compile(r"^(?:[-*_=]\s*){3,}$")
_LINK = re.compile(r"!\[[^\]]*\]\([^)]*\)|\[([^\]]*)\]\([^)]*\)")
_MARKS = re.compile(r"(\*\*|__|~~|`|(?<!\w)[*_](?=\S)|(?<=\S)[*_](?!\w))")


@dataclass(frozen=True, slots=True)
class Part:
    text: str
    heading: bool = False


def _plain(text: str) -> str:
    text = _LINK.sub(lambda link: link[1] or "", text)
    return " ".join(html.unescape(_MARKS.sub("", text)).split())


def parts(script: str) -> list[Part]:
    """Split a script at headings, empty lines and list items, and drop the signs of Markdown."""
    found: list[Part] = []
    open_lines: list[str] = []

    def close() -> None:
        if text := _plain(" ".join(open_lines)):
            found.append(Part(text))
        open_lines.clear()

    for raw in _LEFT_OUT.sub("", script.replace("\r\n", "\n")).split("\n"):
        line = raw.strip().lstrip(">").strip()
        heading = _HEADING.match(line)
        item = _ITEM.match(line)
        if heading or item or not line or _RULE.match(line):
            close()
        if heading:
            if text := _plain(heading[1]):
                found.append(Part(text, heading=True))
        elif line and not _RULE.match(line):
            open_lines.append(line[item.end() :] if item else line)
    close()
    return found


def seconds(found: list[Part]) -> list[float]:
    """Give each part the time that people need to read it, in tenths of a second."""
    speed = reading_speed([Caption(0, 0, part.text) for part in found])
    times = [max(MIN_SCRIPT_SCENE_S, ceil(len(part.text) / speed * 10) / 10) for part in found]
    if times:
        times[-1] = round(times[-1] + max(0.0, MIN_DURATION_S - sum(times)), 1)
    return times


def wrap(text: str, size: int, width: int, font: Font | None) -> str:
    """Break a text into lines that fit the width. A single word can stay wider."""
    lines: list[str] = []
    for word in text.split():
        longer = f"{lines[-1]} {word}" if lines else word
        if lines and line_widths(TextBlock(text=longer, size=size), font)[0] <= width:
            lines[-1] = longer
        else:
            lines.append(word)
    return "\n".join(lines)


def _font(root: Path) -> str:
    """Name the first font of the theme, or else the first font file of the folder."""
    look = theme.load(root)
    named = [token for token in look.tokens if token.kind == FONT and token.file and (root / token.file).is_file()]
    if named:
        return look.film_name(named[0])
    files = sorted(path for path in (root / ASSETS / "fonts").rglob("*") if path.suffix.lower() in (".ttf", ".otf"))
    return files[0].relative_to(root).as_posix() if files else NO_FONT


def film(found: list[Part], root: Path, platform: str) -> dict[str, Any]:
    """Write ``film.json`` for the parts, each in the middle of its own scene."""
    font = _font(root)
    named = font.startswith(theme.PREFIX)
    file = theme.load(root).find(font.removeprefix(theme.PREFIX), (FONT,)).file if named else font
    letters = readable_font(root / file)
    zones = PLATFORMS[platform].zones_for(VERTICAL)
    width = LAYOUT_SIZE[0] - 2 * max(zones.left, zones.right)
    scenes: list[dict[str, Any]] = []
    start = 0.0
    for part, time in zip(found, seconds(found), strict=True):
        end = round(start + time, 1)
        size = SCRIPT_HEADING_SIZE if part.heading else SCRIPT_TEXT_SIZE
        text = wrap(part.text, size, width, letters)
        scenes.append({"start": start, "end": end, "text": text, "size": size, "place": "middle"})
        start = end
    size_px = list(LAYOUT_SIZE)
    return {"duration_s": start, "size": size_px, "background": _BACKGROUND, "font": font, "scenes": scenes}


def _read(script: Path) -> list[Part]:
    if not script.is_file():
        raise FileNotFoundError(f"no such file: {script}, give a Markdown or text file")
    try:
        found = parts(script.read_text(encoding="utf-8-sig"))
    except UnicodeDecodeError:
        raise ValueError(f"cannot read {script.name}: save it with the UTF-8 encoding") from None
    if not found:
        raise ValueError(f"the script {script.name} has no text, write a heading or a paragraph")
    if (total := sum(seconds(found))) > MAX_DURATION_S:
        limit = f"a film takes at most {MAX_DURATION_S} s"
        raise ValueError(f"the script {script.name} needs {total:.0f} s of reading and {limit}, shorten it")
    return found


def from_script(
    script: Path, root: Path, projects_root: Path, slug: str, content: str = AUTO, platform: str = "all"
) -> Path:
    """Create a project with a text film made from the script, and return its directory."""
    found = _read(script)
    written = film(found, root, platform)
    target = new_project(projects_root, slug)
    write_json(target / "data" / "film.json", written)
    config = default_config(slug, content, platform) | {"duration_s": written["duration_s"]}
    write_json(target / "data" / "reel.json", config)
    write_brief(target, slug)
    return target
