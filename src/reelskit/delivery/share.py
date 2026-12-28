"""Serves one film to a phone in the same network for a short time."""

from __future__ import annotations

import contextlib
import ipaddress
import re
import socket
import threading
import time
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from reelskit.delivery.loop_preview import is_loop_preview

FILM_TYPES = {".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm"}
_CHUNK = 1 << 16
_RANGE = re.compile(r"bytes=(\d*)-(\d*)")
_PRIVATE = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


def newest_film(folder: Path) -> Path:
    found = [
        path
        for path in folder.glob("*")
        if path.suffix.lower() in FILM_TYPES and path.is_file() and not path.name.startswith(".")
    ]
    films = [path for path in found if not is_loop_preview(path)]
    if not films:
        raise FileNotFoundError(f"there is no film in {folder}, render one first")
    return max(films, key=lambda path: path.stat().st_mtime_ns)


def home_address(chosen: str | None = None) -> str:
    """Return an address of this computer in a home network. An address that others on the internet see is refused."""
    address = chosen
    if address is None:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            try:
                probe.connect(("10.255.255.255", 9))
                address = probe.getsockname()[0]
            except OSError:
                address = ""
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        parsed = None
    if parsed is None or not any(parsed in network for network in _PRIVATE):
        raise ValueError("found no address in a home network, connect to one or give its address with --address")
    return str(parsed)


def _part(header: str | None, size: int) -> tuple[int, int] | None:
    """Return the first and last byte that a ``Range`` header asks for, or None when it asks for no part."""
    found = _RANGE.fullmatch(header or "")
    if not found or not any(found.groups()):
        return None
    first, last = found.groups()
    if not first:
        return max(size - int(last), 0), size - 1
    return int(first), min(int(last), size - 1) if last else size - 1


class FilmServer(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False

    def __init__(self, address: tuple[str, int], film: Path, route: str, played: Callable[[str], None]) -> None:
        self.film = film
        self.route = route
        self.played = played
        self.seen: set[str] = set()
        self.deadline = float("inf")
        super().__init__(address, _Handler)


class _Handler(BaseHTTPRequestHandler):
    """Answer only for the one secret path. No name from a request ever reaches the file system."""

    server: FilmServer
    timeout = 30
    server_version = "reels"
    sys_version = ""

    def log_message(self, *arguments: object) -> None:
        pass

    def do_HEAD(self) -> None:
        self._answer(body=False)

    def do_GET(self) -> None:
        self._answer(body=True)

    def _answer(self, body: bool) -> None:
        if self.path != self.server.route:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        with self.server.film.open("rb") as film:
            size = film.seek(0, 2)
            part = _part(self.headers.get("Range"), size)
            if part and not 0 <= part[0] <= part[1] < size:
                self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            first, last = part or (0, size - 1)
            self.send_response(HTTPStatus.PARTIAL_CONTENT if part else HTTPStatus.OK)
            self.send_header("Content-Type", FILM_TYPES[self.server.film.suffix.lower()])
            self.send_header("Content-Length", str(last - first + 1))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "no-store")
            if part:
                self.send_header("Content-Range", f"bytes {first}-{last}/{size}")
            self.end_headers()
            if not body:
                return
            if self.client_address[0] not in self.server.seen:
                self.server.seen.add(self.client_address[0])
                self.server.played(self.client_address[0])
            film.seek(first)
            with contextlib.suppress(ConnectionError, TimeoutError):
                self._send(film.read, last - first + 1)

    def _send(self, read: Callable[[int], bytes], left: int) -> None:
        while left > 0 and time.monotonic() < self.server.deadline:
            if not (chunk := read(min(left, _CHUNK))):
                return
            self.wfile.write(chunk)
            left -= len(chunk)


def serve(server: FilmServer, seconds: float) -> None:
    """Answer until the time ends or Ctrl+C, then close the port."""
    server.deadline = time.monotonic() + seconds
    worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
    worker.start()
    try:
        while time.monotonic() < server.deadline:
            time.sleep(min(0.2, max(server.deadline - time.monotonic(), 0)))
    finally:
        server.shutdown()
        server.server_close()
