"""Asks the API of Pexels for photos and clips. https://www.pexels.com/api/documentation/ was checked on 2026-12-26.

Each function sends one request and never repeats it, because a key has a limited number of them.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import PurePosixPath
from typing import Any, NamedTuple
from urllib.parse import urlencode, urlsplit

from reelskit import download
from reelskit.delivery.profiles import SIZES
from reelskit.integrations.tokens import Token, TokenError, load_token
from reelskit.project.notes import brief

NAME = "Pexels"
API = "https://api.pexels.com/v1"
SITE = "https://www.pexels.com"
KEY_PAGE = f"{SITE}/api/"
PHOTO, VIDEO = "photo", "video"
TERMS_UPDATED = "2026-10-20"
TERMS = f"""Terms of {NAME}, last changed on {TERMS_UPDATED}: {SITE}/license/ and {SITE}/terms-of-service/
- The photos and clips are free, also in paid work. A credit is not required, but {NAME} asks for one when possible.
- Do not show people in a bad light, and do not suggest that they or a brand in the picture recommend something.
- Do not sell or pass on the files unchanged, and do not use them in a logo or a trademark.
- Do not collect many files with a program. A free key allows 200 requests an hour and 20,000 a month.
This is a summary and not legal advice."""
PER_PAGE = 15
ORIENTATIONS = ("portrait", "landscape", "square")
PHOTO_TYPES = frozenset({".jpeg", ".jpg", ".png"})
MAX_TEXT = 200
_SEARCH = {PHOTO: ("search", "photos"), VIDEO: ("videos/search", "videos")}
_ONE = {PHOTO: "photos", VIDEO: "videos/videos"}
_FRAME = SIZES["1080p"]


class StockError(RuntimeError):
    """The library refused a request, or its answer is of no use."""


@dataclass(frozen=True, slots=True)
class Item:
    """One photo or clip of the library. ``seconds`` is 0 for a photo."""

    kind: str
    number: int
    title: str
    author: str
    author_link: str
    link: str
    width: int
    height: int
    seconds: int
    preview: str


class Results(NamedTuple):
    items: list[Item]
    total: int


class Original(NamedTuple):
    """The file to download, with its size in pixels."""

    address: str
    file_type: str
    width: int
    height: int


def key() -> Token:
    """Read the key. A line break in it would end up in an error message, together with the key."""
    try:
        token = load_token(NAME.lower())
    except TokenError as error:
        raise TokenError(f"{error} A key is free: {KEY_PAGE}") from None
    if not re.fullmatch(r"[!-~]+", token.value):
        raise TokenError(f"the key for {NAME} has a space or a letter that no key has, copy it again from {KEY_PAGE}")
    return token


def _refusal(status: int) -> str:
    if status in {HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN}:
        return f"{NAME} did not accept the key, compare it with the one on {KEY_PAGE}"
    if status == HTTPStatus.TOO_MANY_REQUESTS:
        return f"{NAME} accepts no more requests with this key for now, try again in an hour, see {KEY_PAGE}"
    return ""


def _ask[T](token: Token, path: str, read: Callable[[Any], T], **query: str | int) -> T:
    address = f"{API}/{path}{f'?{urlencode(query)}' if query else ''}"
    try:
        return read(json.loads(download.read(address, headers={"Authorization": token.value})))
    except download.DownloadError as error:
        if message := _refusal(error.status):
            raise StockError(message) from None
        raise
    except AttributeError, LookupError, TypeError, ValueError, RecursionError:
        raise StockError(f"{NAME} sent an answer that the kit cannot read") from None


def _link(value: object) -> str:
    """Refuse an address with characters that could change what a terminal shows."""
    if not isinstance(value, str) or not re.fullmatch(r"https?://[!-~]+", value):
        raise ValueError("not an address")
    return value


def _author(value: str) -> str:
    """Refuse a file without an author, because its entry in the manifest would not be complete."""
    if name := brief(value, MAX_TEXT):
        return name
    raise ValueError("no author")


def _title(link: str) -> str:
    """Read the title of a clip from its address, such as ``/video/hot-coffee-1234/``, because it has no other one."""
    words = PurePosixPath(urlsplit(link).path).name.split("-")
    return " ".join(words[:-1])


def _item(kind: str, raw: Any) -> Item:
    link = _link(raw["url"])
    photo = kind == PHOTO
    return Item(
        kind=kind,
        number=int(raw["id"]),
        title=brief(str(raw.get("alt") or _title(link)), MAX_TEXT),
        author=_author(raw["photographer"] if photo else raw["user"]["name"]),
        author_link=_link(raw["photographer_url"] if photo else raw["user"]["url"]),
        link=link,
        width=int(raw["width"]),
        height=int(raw["height"]),
        seconds=0 if photo else int(raw["duration"]),
        preview=_link(raw["src"]["medium"] if photo else raw["image"]),
    )


def _best_file(files: Any) -> Original:
    """Choose the smallest MP4 file that fills the frame without being enlarged, or the largest one."""
    found = [
        Original(_link(file["link"]), ".mp4", int(file["width"]), int(file["height"]))
        for file in files
        if file["file_type"] == "video/mp4" and file["width"] and file["height"]
    ]
    large = [file for file in found if file.width >= _FRAME.width and file.height >= _FRAME.height]
    return min(large, key=_area) if large else max(found, key=_area)


def _area(file: Original) -> int:
    return file.width * file.height


def _original(item: Item, raw: Any) -> Original:
    if item.kind == VIDEO:
        return _best_file(raw["video_files"])
    address = _link(raw["src"]["original"])
    file_type = PurePosixPath(urlsplit(address).path).suffix.lower()
    if file_type not in PHOTO_TYPES:
        raise ValueError("not a photo")
    return Original(address, file_type, item.width, item.height)


def search(token: Token, words: str, kind: str, orientation: str = "", page: int = 1) -> Results:
    path, field = _SEARCH[kind]
    query: dict[str, str | int] = {"query": words, "per_page": PER_PAGE, "page": page}
    if orientation:
        query["orientation"] = orientation
    return _ask(
        token,
        path,
        lambda answer: Results([_item(kind, raw) for raw in answer[field]], int(answer["total_results"])),
        **query,
    )


def find(token: Token, kind: str, number: int) -> tuple[Item, Original]:
    def read(raw: Any) -> tuple[Item, Original]:
        item = _item(kind, raw)
        return item, _original(item, raw)

    try:
        return _ask(token, f"{_ONE[kind]}/{number}", read)
    except download.DownloadError as error:
        if error.status == HTTPStatus.NOT_FOUND:
            raise StockError(f"{NAME} has no {kind} with the number {number}") from None
        raise
