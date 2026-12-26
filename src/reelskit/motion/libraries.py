"""Animation libraries of other projects that a film page may use. The kit contains none of them."""

from __future__ import annotations

import posixpath
import re

_GSAP = r"(gsap|SplitText|CustomEase|EasePack|(DrawSVG|MorphSVG|MotionPath|ScrambleText|Text)Plugin)(\.min)?\.js"
_ANIME = r"anime\.(esm|umd)(\.min)?\.js"
_SOURCES = (
    (re.compile(_GSAP), "GSAP", "the folder dist of the npm package gsap"),
    (re.compile(_ANIME), "anime.js", "the folder dist/bundles of the npm package animejs"),
)


def where_to_get(path: str) -> str:
    """Say where a missing library file comes from. Other files get an empty text."""
    name = posixpath.basename(path)
    for pattern, library, source in _SOURCES:
        if pattern.fullmatch(name):
            return f"the kit does not contain {library}. Take {name} from {source} and put it at this path"
    return ""
