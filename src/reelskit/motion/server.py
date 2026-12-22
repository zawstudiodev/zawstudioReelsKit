from __future__ import annotations

import contextlib
import functools
import http.server
import os
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import override

RUNTIME = Path(__file__).parent / "runtime"
RUNTIME_URL = "/@reelskit/"
MIME_TYPES = {".js": "text/javascript", ".svg": "image/svg+xml"}


class _Handler(http.server.SimpleHTTPRequestHandler):
    @override
    def translate_path(self, path: str) -> str:
        if path.startswith(RUNTIME_URL):
            return str(RUNTIME / Path(path.split("?")[0]).name)
        return super().translate_path(path)

    @override
    def guess_type(self, path: str | os.PathLike[str]) -> str:
        return MIME_TYPES.get(Path(path).suffix) or super().guess_type(path)

    @override
    def log_message(self, format: str, *args: object) -> None:
        return


class _Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 256


@contextlib.contextmanager
def serve(root: Path) -> Iterator[str]:
    """Serve the repository on a random loopback port while the browsers render."""
    server = _Server(("127.0.0.1", 0), functools.partial(_Handler, directory=str(root)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()
