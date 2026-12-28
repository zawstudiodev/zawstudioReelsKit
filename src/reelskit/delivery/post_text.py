"""Compares the text of a post with the limits of each platform, counted the way the platform counts."""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path

from reelskit.delivery.profiles import PLATFORMS, PostLimits
from reelskit.standards import X_URL_LENGTH

POST_TEXT = "publish.md"
_URL = re.compile(r"https?://\S+")
_HASHTAG = re.compile(r"(?<![\w&])#\w*[^\W\d_]\w*")
_X_SINGLE = ((0, 4351), (8192, 8205), (8208, 8223), (8242, 8247))
_EMOJI = "[\U0001f000-\U0001faff\u2600-\u27bf\u2b00-\u2bff]"
_EMOJI_PART = re.compile(f"{_EMOJI}|[\u200d\ufe0f]")
_X_SEQUENCE = re.compile(
    "[\U0001f1e6-\U0001f1ff]{2}|"
    f"{_EMOJI}[\ufe0f\U0001f3fb-\U0001f3ff]*(\u200d{_EMOJI}[\ufe0f\U0001f3fb-\U0001f3ff]*)*"
)


def post_file(project: Path, platform: str) -> Path | None:
    """Return the text that belongs to one platform, or the one for all of them."""
    files = (project / f"publish.{platform}.md", project / POST_TEXT)
    return next((file for file in files if file.is_file()), None)


def _x_length(text: str) -> int:
    """Count as X does: a link has a fixed length, an emoji and most letters outside Latin alphabets count twice."""
    text, links = _URL.subn("", text)
    text, emoji = _X_SEQUENCE.subn("", text)
    letters = sum(1 if any(low <= ord(char) <= high for low, high in _X_SINGLE) else 2 for char in text)
    return letters + 2 * emoji + X_URL_LENGTH * links


def length(text: str, limits: PostLimits) -> int:
    if limits.count == "x":
        return _x_length(text)
    if limits.count == "utf-16":
        return len(text.encode("utf-16-le")) // 2
    if limits.count == "emoji bytes":
        return len(_EMOJI_PART.sub(lambda found: "_" * len(found[0].encode()), text))
    return len(text)


def hashtags(text: str) -> int:
    return len(_HASHTAG.findall(_URL.sub(" ", text)))


def _too_much(name: str, text: str, platform: str, limits: PostLimits) -> list[str]:
    counted = (
        ("characters", length(text, limits), limits.characters),
        ("hashtags", hashtags(text), limits.hashtags),
    )
    return [
        f"{name} has {found} {what}, the limit for {platform} is {limit}"
        for what, found, limit in counted
        if limit is not None and found > limit
    ]


def post_notes(project: Path, platforms: Sequence[str]) -> list[str]:
    """Return where the post text of the project is too long or has too many hashtags for one of the platforms."""
    notes: list[str] = []
    for platform in platforms:
        limits, file = PLATFORMS[platform].post, post_file(project, platform)
        if limits is None or file is None:
            continue
        try:
            text = file.read_text(encoding="utf-8-sig").strip()
        except (OSError, UnicodeDecodeError) as error:
            notes.append(f"cannot read {file.name}: save it as UTF-8, {error}")
            continue
        notes += _too_much(file.name, text, platform, limits)
    return notes
