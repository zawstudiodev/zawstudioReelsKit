"""The two servers of a preview. The film has its own one, so that a page from somebody else cannot use the controls."""

from __future__ import annotations

import errno
import json
import os
import shutil
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from functools import partial
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from mimetypes import guess_type
from pathlib import Path
from typing import Any, override
from urllib.parse import parse_qsl, urlsplit

from reelskit.loopback import FileServer
from reelskit.motion.access import Refused
from reelskit.motion.server import MIME_TYPES
from reelskit.preview import film_page
from reelskit.preview.session import Session

ADDRESS = "127.0.0.1"
NAMES = (ADDRESS, "localhost")
DEFAULT_PORT = 8766
OWN_HEADER = "X-Reels-Preview"
MAX_BODY = 4 * 2**20
NEWS_LIMIT_S = 20.0
IDLE_LIMIT_S = 30.0
PAGE = Path(__file__).parent / "page"
PAGE_FILES = {"/": ("index.html", "text/html"), "/page.css": ("page.css", "text/css")} | {
    f"/{name}": (name, "text/javascript") for name in ("page.js", "player.js", "screen.js", "server.js")
}
PORT_TAKEN = (errno.EADDRINUSE, errno.EACCES)

type Answer = tuple[bytes, str]


class PortTakenError(ValueError):
    """Raised when another program uses the port."""


@dataclass
class Ports:
    """Both servers name each other in their rules, so each port is filled in when its server has one."""

    kit: int = 0
    film: int = 0


def _as_json(**values: object) -> Answer:
    return json.dumps(values, ensure_ascii=False).encode(), "application/json"


class _Server(FileServer):
    """On Windows two programs with a reused address would share one port, and the browser could reach either."""

    allow_reuse_address = os.name != "nt"


class _Handler(BaseHTTPRequestHandler):
    timeout = IDLE_LIMIT_S

    def __init__(self, *args: Any, session: Session, ports: Ports) -> None:
        self._session = session
        self._ports = ports
        super().__init__(*args)

    @override
    def parse_request(self) -> bool:
        """Refuse a site whose name leads to this computer, because the browser would let it read the answers."""
        if not super().parse_request():
            return False
        if urlsplit(f"//{self.headers.get('Host', '')}").hostname in NAMES:
            return True
        self.send_error(HTTPStatus.FORBIDDEN)
        return False

    @override
    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def _send(self, body: bytes, kind: str, status: HTTPStatus = HTTPStatus.OK, policy: str = "") -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        if policy:
            self.send_header("Content-Security-Policy", policy)
        self.end_headers()
        self.wfile.write(body)

    @override
    def log_message(self, format: str, *args: object) -> None:
        return


class _FilmHandler(_Handler):
    """Sends the files that the film may read, with the script of the preview in its page."""

    def do_GET(self) -> None:
        try:
            if self.path == film_page.SCRIPT_PATH:
                self._send(film_page.script(self._session.page_film()), MIME_TYPES[".js"])
            else:
                self._send_file(self._session.find(self.path))
        except Refused as reason:
            self.send_error(HTTPStatus.FORBIDDEN, str(reason))
        except FileNotFoundError:
            self.send_error(HTTPStatus.NOT_FOUND)

    def _send_file(self, file: Path) -> None:
        film = self._session.page_film()
        kind = MIME_TYPES.get(file.suffix) or guess_type(file)[0] or "application/octet-stream"
        if film.shows(file):
            viewers = [f"http://{name}:{self._ports.kit}" for name in NAMES]
            self._send(film_page.with_script(file.read_bytes(), film), kind, policy=film_page.policy(film, viewers))
            return
        with file.open("rb") as source:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(os.fstat(source.fileno()).st_size))
            self.end_headers()
            shutil.copyfileobj(source, self.wfile)


class _KitHandler(_Handler):
    """Sends the page of the preview and answers its questions."""

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path in PAGE_FILES:
            name, kind = PAGE_FILES[path]
            self._send((PAGE / name).read_bytes(), f"{kind}; charset=utf-8", policy=self._policy())
        else:
            self._answer({"/state": self._state, "/media": self._media, "/frame": self._frame}.get(path))

    def do_POST(self) -> None:
        """Only the own page can add the header, because the browser does not let another site send it here."""
        self._sent = self._read_body()
        if self.headers.get(OWN_HEADER) is None:
            self.send_error(HTTPStatus.FORBIDDEN)
        else:
            self._answer({"/clips": self._cut_clips, "/save": self._save}.get(urlsplit(self.path).path))

    def _policy(self) -> str:
        film = f"http://{ADDRESS}:{self._ports.film}"
        return (
            "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src blob: data:; "
            f"media-src blob:; frame-src {film}; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
        )

    def _answer(self, answer: Callable[[], Answer] | None) -> None:
        if answer is None:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        try:
            body, kind = answer()
        except (OSError, RuntimeError, TypeError, ValueError) as error:
            self._send(*_as_json(problem=str(error)), HTTPStatus.CONFLICT)
        else:
            self._send(body, kind)

    def _number(self, name: str) -> int:
        """Read a whole number from the address."""
        return int(dict(parse_qsl(urlsplit(self.path).query)).get(name, ""))

    def _read_body(self) -> bytes:
        """Read it before any answer, because Windows drops the connection when a part of it stays unread."""
        length = self.headers.get("Content-Length", "")
        return self.rfile.read(min(int(length), MAX_BODY)) if length.isdecimal() else b""

    def _state(self) -> Answer:
        facts = self._session.board.read(self._number("seen"), NEWS_LIMIT_S)
        return _as_json(**facts, film=f"http://{ADDRESS}:{self._ports.film}")

    def _media(self) -> Answer:
        return self._session.media(self._number("version")), "application/octet-stream"

    def _frame(self) -> Answer:
        return self._session.frame(self._number("number")), "image/png"

    def _cut_clips(self) -> Answer:
        return _as_json(folder=self._session.clip_folder(json.loads(self._sent)))

    def _save(self) -> Answer:
        return _as_json(file=self._session.save_frame(int(json.loads(self._sent))))


def _open_server(port: int, handler: Callable[..., BaseHTTPRequestHandler]) -> _Server:
    try:
        return _Server((ADDRESS, port), handler)
    except OSError as error:
        if error.errno not in PORT_TAKEN:
            raise
        raise PortTakenError(f"port {port} is not free. Choose another one with --port, or 0 for any") from None


def _open_kit(port: int | None, handler: Callable[..., BaseHTTPRequestHandler]) -> _Server:
    """Open the port that the user chose. The usual one may be taken by another preview, and then any port will do."""
    try:
        return _open_server(DEFAULT_PORT if port is None else port, handler)
    except PortTakenError:
        if port is not None:
            raise
        return _open_server(0, handler)


@contextmanager
def open_preview(session: Session, port: int | None) -> Iterator[tuple[str, Callable[[], None]]]:
    """Yield the address of the preview and the function that serves it until the user stops it."""
    ports = Ports()
    with (
        _open_kit(port, partial(_KitHandler, session=session, ports=ports)) as kit,
        _open_server(0, partial(_FilmHandler, session=session, ports=ports)) as film,
    ):
        ports.kit, ports.film = kit.server_port, film.server_port
        threading.Thread(target=film.serve_forever, daemon=True).start()
        try:
            yield f"http://{ADDRESS}:{ports.kit}", kit.serve_forever
        finally:
            film.shutdown()
