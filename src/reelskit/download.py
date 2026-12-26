"""Downloads for the commands that a person runs to get a file from the internet. Nothing else in the kit uses it."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import closing
from http.client import HTTPException, HTTPMessage
from pathlib import Path
from types import MappingProxyType
from typing import IO, Any, override
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

MEGABYTE = 1024 * 1024
TIMEOUT_S = 30
AGENT = {"User-Agent": "zawstudioReelsKit"}
NO_HEADERS: Mapping[str, str] = MappingProxyType({})
_BLOCK = 64 * 1024
_THIS_COMPUTER = "127.0.0.1"


class DownloadError(RuntimeError):
    """A download that did not work. ``status`` is the answer of the server, or 0 when there was none."""

    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


def _require_https(address: str) -> str:
    """Return the host. Only a server on this computer, as in the tests, may work without encryption."""
    parts = urlsplit(address)
    if not parts.hostname or (parts.scheme != "https" and (parts.scheme, parts.hostname) != ("http", _THIS_COMPUTER)):
        raise DownloadError(f"refused to download over an address without https: {parts.scheme}://{parts.netloc}")
    return parts.netloc


class _SafeRedirects(HTTPRedirectHandler):
    """Follows a redirect only over https and gives the headers of the request, such as a token, to no other host."""

    @override
    def redirect_request(
        self, req: Request, fp: IO[bytes], code: int, msg: str, headers: HTTPMessage, newurl: str
    ) -> Request | None:
        host = _require_https(newurl)
        request = super().redirect_request(req, fp, code, msg, headers, newurl)
        if request is not None and host != urlsplit(req.full_url).netloc:
            request.headers = {name.capitalize(): value for name, value in AGENT.items()}
        return request


def _open(address: str, headers: Mapping[str, str]) -> Any:
    host = _require_https(address)
    try:
        return build_opener(_SafeRedirects).open(Request(address, headers=AGENT | dict(headers)), timeout=TIMEOUT_S)
    except HTTPError as error:
        with error:
            raise DownloadError(f"{host} answered with status {error.code} ({error.reason})", error.code) from None
    except (URLError, OSError, HTTPException) as error:
        reason = error.reason if isinstance(error, URLError) else error
        raise DownloadError(f"no answer from {host}: {reason}") from None


def _blocks(address: str, limit: int, headers: Mapping[str, str]) -> Iterator[bytes]:
    host, size = urlsplit(address).netloc, 0
    with closing(_open(address, headers)) as answer:
        try:
            while block := answer.read(_BLOCK):
                size += len(block)
                if size > limit:
                    raise DownloadError(f"the file on {host} is larger than {limit // MEGABYTE} MB, so it was refused")
                yield block
            missing = answer.length
        except (OSError, HTTPException) as error:
            raise DownloadError(f"the download from {host} stopped: {error}") from None
    if missing:
        raise DownloadError(f"the download from {host} stopped before its end")


def read(address: str, limit: int = MEGABYTE, headers: Mapping[str, str] = NO_HEADERS) -> bytes:
    """Return a small file or an answer of a service. A larger one than ``limit`` bytes is refused."""
    return b"".join(_blocks(address, limit, headers))


def save(address: str, target: Path, limit: int, headers: Mapping[str, str] = NO_HEADERS) -> None:
    """Save a file. The target appears only when the whole file is there."""
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(f".{target.name}.part")
    try:
        with part.open("wb") as file:
            file.writelines(_blocks(address, limit, headers))
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)
