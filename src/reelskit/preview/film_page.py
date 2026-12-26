"""Changes that let the browser of the user show a film page inside the preview."""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path

from reelskit.preview.films import PageFilm

SCRIPT_PATH = "/@preview/film.js"
GLUE = Path(__file__).parent / "page" / "film.js"
_START = re.compile(rb"<head(?:\s[^>]*)?>|<html(?:\s[^>]*)?>|<!doctype[^>]*>", re.IGNORECASE)


def with_script(page: bytes, film: PageFilm) -> bytes:
    """Add the script of the preview before every script of the page."""
    tag = f'<script src="{SCRIPT_PATH}" data-fps="{film.fps}" data-frames="{film.frames}"></script>'.encode()
    places = {found[0][:5].lower(): found.end() for found in reversed([*_START.finditer(page)])}
    place = places.get(b"<head") or places.get(b"<html") or places.get(b"<!doc") or 0
    return page[:place] + tag + page[place:]


def script(film: PageFilm) -> bytes:
    return "\n".join((*film.scripts, GLUE.read_text("utf-8"))).encode()


def policy(film: PageFilm, viewers: Sequence[str]) -> str:
    """Give the page the same limits as in a render: its own server and the addresses that ``motion.json`` allows."""
    sockets = [address.replace("http", "ws", 1) for address in film.spec.allow_network]
    sources = " ".join(("'self' data: blob: 'unsafe-inline' 'unsafe-eval'", *film.spec.allow_network, *sockets))
    return f"default-src {sources}; frame-ancestors {' '.join(viewers)}"
