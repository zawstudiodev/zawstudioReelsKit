from __future__ import annotations

import contextlib
import http.server
import os
import re
import threading
import urllib.parse
from collections.abc import Callable, Iterator
from http import HTTPStatus
from pathlib import Path
from typing import Any, BinaryIO, cast, override

from reelskit.loopback import LoopbackServer
from reelskit.motion import map_tiles
from reelskit.motion.access import Access, Refused, film_access
from reelskit.motion.spec import MotionSpec

MIME_TYPES = {".js": "text/javascript", ".mjs": "text/javascript", ".json": "application/json", ".svg": "image/svg+xml"}
_RANGE = re.compile(r"bytes=(\d*)-(\d*)")


class _Part:
    """The part of an open file that a range asks for. ``copyfile`` reads it to the end."""

    def __init__(self, file: BinaryIO, length: int) -> None:
        self._file, self._left = file, length

    def read(self, size: int = -1) -> bytes:
        size = self._left if size < 0 else min(size, self._left)
        data = self._file.read(size) if size > 0 else b""
        self._left -= len(data)
        return data

    def close(self) -> None:
        self._file.close()


def _bounds(header: str) -> tuple[int | None, int | None] | None:
    """The first and last byte that a ``Range`` header names, or None when the header is to be ignored."""
    match = _RANGE.fullmatch(header.strip())
    if match is None or match.groups() == ("", ""):
        return None
    try:
        first, last = (int(number) if number else None for number in match.groups())
    except ValueError:
        return None
    return first, last


class FileHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args: Any, access: Access, **options: Any) -> None:
        self._access = access
        super().__init__(*args, **options)

    @override
    def parse_request(self) -> bool:
        """Check the file before any other step, so that the file which was checked is the one that is sent."""
        if not super().parse_request():
            return False
        try:
            self._file = self._access.find(self.path)
        except Refused as reason:
            self.send_error(HTTPStatus.FORBIDDEN, str(reason))
        except FileNotFoundError:
            self.send_error(HTTPStatus.NOT_FOUND)
        else:
            return True
        return False

    @override
    def do_GET(self) -> None:
        if (answer := map_tiles.answer(self._file, self.path)) is None:
            super().do_GET()
            return
        kind, content = answer
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    @override
    def translate_path(self, path: str) -> str:
        return str(self._file)

    @override
    def guess_type(self, path: str | os.PathLike[str]) -> str:
        return MIME_TYPES.get(Path(path).suffix) or super().guess_type(path)

    @override
    def end_headers(self) -> None:
        self.send_header("Accept-Ranges", "bytes")
        super().end_headers()

    @override
    def send_head(self) -> BinaryIO | None:
        """Answer one byte range with 206, as browsers ask for parts of a video or a sound file to seek in them.

        Other range forms, such as several ranges at once, get the whole file, which HTTP allows. So does a range
        with a number too long for ``int``. A HEAD request ignores the range, as HTTP asks.
        """
        # The check of the path drops a slash at the end, but clip.mp4/ names a folder, and there is none.
        if urllib.parse.urlsplit(self.path).path.endswith("/"):
            self.send_error(HTTPStatus.NOT_FOUND)
            return None
        bounds = _bounds(self.headers.get("Range", "")) if self.command == "GET" else None
        path = Path(self.translate_path(self.path))
        if bounds is None or not path.is_file():
            return super().send_head()
        size = path.stat().st_size
        first, last = bounds
        if first is None:
            start, end = max(0, size - cast("int", last)), size - 1
        else:
            start, end = first, size - 1 if last is None else min(last, size - 1)
        if start >= size or end < start:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return None
        file = path.open("rb")
        try:
            file.seek(start)
            self.send_response(206)
            self.send_header("Content-Type", self.guess_type(path))
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Length", str(end - start + 1))
            self.end_headers()
        except BaseException:
            file.close()  # the browser may close the connection before it gets the headers
            raise
        return cast("BinaryIO", _Part(file, end - start + 1))

    @override
    def log_message(self, format: str, *args: object) -> None:
        return


class _Server(LoopbackServer):
    daemon_threads = True
    request_queue_size = 256

    @override
    def finish_request(self, request: Any, client_address: Any) -> None:
        """Stay quiet when the browser leaves before the end of an answer, as it does when an error stops the film."""
        with contextlib.suppress(ConnectionError):
            super().finish_request(request, client_address)


class FilmServer:
    """Serves the files of one film at a time on a random loopback port. Another film keeps the same address."""

    def __init__(self, root: Path, spec: MotionSpec, handler: Callable[..., FileHandler] = FileHandler) -> None:
        self._handler = handler
        self.show(root, spec)
        self._server = _Server(("127.0.0.1", 0), self._answer)
        self.address = f"http://127.0.0.1:{self._server.server_address[1]}"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def _answer(self, *request: Any) -> FileHandler:
        return self._handler(*request, access=self._access)

    def show(self, root: Path, spec: MotionSpec) -> None:
        self._access = film_access(root, spec.page, spec.allow_folders)

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()


@contextlib.contextmanager
def serve(root: Path, spec: MotionSpec) -> Iterator[str]:
    """Serve the files of one film while the browsers render."""
    server = FilmServer(root, spec)
    try:
        yield server.address
    finally:
        server.close()
