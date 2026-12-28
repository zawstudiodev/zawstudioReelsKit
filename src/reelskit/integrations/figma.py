"""Reading a design from the Figma REST API. Only ``reels import figma`` with a link uses the network."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterable
from typing import Any

from reelskit.integrations.tokens import Token, redact

API = "https://api.figma.com/v1"
TIMEOUT_S = 60
_LINK = re.compile(r"^https://(?:www\.)?figma\.com/(?:design|file)/([A-Za-z0-9]+)(?:[/?#]|$)")


class FigmaError(RuntimeError):
    """A request that Figma did not answer as expected."""


def file_key(link: str) -> str:
    match = _LINK.match(link)
    if match is None:
        raise ValueError("give a link such as https://www.figma.com/design/<key>/<name>")
    return match[1]


def download(url: str, token: Token | None = None) -> bytes:
    """Read one address. The token goes only to the API and never follows a redirect."""
    if not url.startswith("https://"):
        raise FigmaError("Figma named an address that is not https")
    request = urllib.request.Request(url)
    if token is not None:
        request.add_unredirected_header("X-Figma-Token", token.value)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            return bytes(response.read())
    except urllib.error.HTTPError as error:
        hint = ", check the token and that it can read this file" if error.code in (401, 403) else ""
        raise FigmaError(f"Figma answered with status {error.code}{hint}") from None
    except OSError as error:
        secrets = [token] if token else []
        raise FigmaError(redact(f"could not reach Figma: {error}", secrets)) from None


class Client:
    def __init__(self, key: str, token: Token) -> None:
        self.key, self.token = key, token

    def _get(self, path: str) -> dict[str, Any]:
        try:
            answer = json.loads(download(f"{API}/{path}", self.token))
        except ValueError:
            raise FigmaError("Figma sent an answer that is not JSON") from None
        if not isinstance(answer, dict):
            raise FigmaError("Figma sent an answer of an unknown shape")
        return answer

    def file(self) -> dict[str, Any]:
        return self._get(f"files/{self.key}")

    def renders(self, ids: Iterable[str], kind: str, **options: str) -> dict[str, bytes]:
        """Return the picture of each node as ``svg`` or ``png``."""
        asked = list(ids)
        if not asked:
            return {}
        query = urllib.parse.urlencode({"ids": ",".join(asked), "format": kind, **options})
        links = self._get(f"images/{self.key}?{query}").get("images") or {}
        missing = [node for node in asked if not links.get(node)]
        if missing:
            raise FigmaError(f"Figma could not draw {len(missing)} layers, such as the node {missing[0]}")
        return {node: download(links[node]) for node in asked}
