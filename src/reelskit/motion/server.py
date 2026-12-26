from __future__ import annotations

import contextlib
import functools
import http.server
import io
import os
import threading
from collections.abc import Iterator
from http import HTTPStatus
from pathlib import Path
from typing import Any, BinaryIO, override

from reelskit.loopback import LoopbackServer
from reelskit.motion.access import Access, Refused, film_access
from reelskit.motion.spec import MotionSpec
from reelskit.project.mask import WordMask
from reelskit.project.masked_json import masked_json

MIME_TYPES = {".js": "text/javascript", ".json": "application/json", ".svg": "image/svg+xml"}


class _Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args: Any, access: Access, mask: WordMask | None = None, **options: Any) -> None:
        self._access = access
        self._mask = mask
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
    def send_head(self) -> io.BytesIO | BinaryIO | None:
        """Send a caption file without the masked words, and every other file as it is."""
        is_data = self._mask is not None and self._file.suffix.lower() == ".json"
        content = masked_json(self._mask.rules, self._file.read_bytes()) if self._mask and is_data else None
        if content is None:
            return super().send_head()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", MIME_TYPES[".json"])
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        return io.BytesIO(content)

    @override
    def translate_path(self, path: str) -> str:
        return str(self._file)

    @override
    def guess_type(self, path: str | os.PathLike[str]) -> str:
        return MIME_TYPES.get(Path(path).suffix) or super().guess_type(path)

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


@contextlib.contextmanager
def serve(root: Path, spec: MotionSpec) -> Iterator[str]:
    """Serve the files of one film on a random loopback port while the browsers render."""
    access = film_access(root, spec.page, spec.allow_folders)
    server = _Server(("127.0.0.1", 0), functools.partial(_Handler, access=access, mask=spec.mask))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()
