"""Search and download from the Pexels API. Only the commands of ``reels stock`` use the network."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from reelskit import __version__, standards
from reelskit.integrations.tokens import Token, redact

API = "https://api.pexels.com/v1"
TIMEOUT_S = 120
KINDS = ("photo", "video")
_ENDPOINTS = {"photo": ("search", "photos", "photos"), "video": ("videos/search", "videos/videos", "videos")}


class PexelsError(RuntimeError):
    """A request that Pexels did not answer as expected."""


@dataclass(frozen=True, slots=True)
class Item:
    id: int
    kind: str
    page: str
    author: str
    author_page: str
    file: str
    preview: str
    width: int
    height: int


def fetch(url: str, token: Token | None = None) -> tuple[bytes, Mapping[str, str]]:
    """Read one https address. The key goes only to the address that is asked and never follows a redirect."""
    if not url.startswith("https://"):
        raise PexelsError("Pexels named an address that is not https")
    request = urllib.request.Request(url, headers={"User-Agent": f"reels/{__version__}"})
    if token is not None:
        request.add_unredirected_header("Authorization", token.value)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            return bytes(response.read()), dict(response.headers)
    except urllib.error.HTTPError as error:
        hints = {401: ", check the key", 403: ", check the key", 429: ", the limit of requests is used up, try later"}
        raise PexelsError(f"Pexels answered with status {error.code}{hints.get(error.code, '')}") from None
    except OSError as error:
        raise PexelsError(redact(f"could not reach Pexels: {error}", [token] if token else [])) from None


def _video_file(files: list[dict[str, Any]]) -> str:
    """Take the smallest MP4 that fills a full HD frame, or else the largest one."""
    usable = [file for file in files if file.get("file_type") == "video/mp4" and file.get("width")]
    if not usable:
        raise PexelsError("Pexels gave no MP4 file for this video")
    ordered = sorted(usable, key=lambda file: max(file["width"], file["height"]))
    enough = (file for file in ordered if max(file["width"], file["height"]) >= standards.STOCK_VIDEO_SIDE)
    return str(next(enough, ordered[-1])["link"])


def _item(kind: str, data: Mapping[str, Any]) -> Item:
    try:
        if kind == "photo":
            author, author_page = data["photographer"], data["photographer_url"]
            file, preview = data["src"]["original"], data["src"]["medium"]
        else:
            author, author_page = data["user"]["name"], data["user"]["url"]
            file, preview = _video_file(data["video_files"]), data["image"]
        return Item(
            int(data["id"]),
            kind,
            str(data["url"]),
            str(author),
            str(author_page),
            str(file),
            str(preview),
            int(data["width"]),
            int(data["height"]),
        )
    except (KeyError, TypeError, ValueError):
        raise PexelsError("Pexels sent an answer of an unknown shape") from None


class Client:
    def __init__(self, token: Token) -> None:
        self.token = token
        self.remaining: str | None = None

    def _get(self, path: str) -> dict[str, Any]:
        content, headers = fetch(f"{API}/{path}", self.token)
        self.remaining = next(
            (value for name, value in headers.items() if name.lower() == "x-ratelimit-remaining"), None
        )
        try:
            answer = json.loads(content)
        except ValueError:
            raise PexelsError("Pexels sent an answer that is not JSON") from None
        if not isinstance(answer, dict):
            raise PexelsError("Pexels sent an answer of an unknown shape")
        return answer

    def search(self, kind: str, text: str, count: int) -> list[Item]:
        search, _, field = _ENDPOINTS[kind]
        query = urllib.parse.urlencode({"query": text, "per_page": count})
        return [_item(kind, data) for data in self._get(f"{search}?{query}").get(field, [])]

    def get(self, kind: str, number: int) -> Item:
        return _item(kind, self._get(f"{_ENDPOINTS[kind][1]}/{number}"))
