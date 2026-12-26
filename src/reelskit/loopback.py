from __future__ import annotations

import contextlib
from http.server import ThreadingHTTPServer
from socketserver import TCPServer
from typing import Any, override


class LoopbackServer(ThreadingHTTPServer):
    """HTTP server that starts at once. The standard one first asks DNS for the name of its own address."""

    @override
    def server_bind(self) -> None:
        TCPServer.server_bind(self)
        self.server_name, self.server_port = str(self.server_address[0]), int(self.server_address[1])


class FileServer(LoopbackServer):
    """Sends files to a browser, which asks for many of them at once."""

    daemon_threads = True
    request_queue_size = 256

    @override
    def finish_request(self, request: Any, client_address: Any) -> None:
        """Stay quiet when the browser leaves before the end of an answer, as it does when an error stops the film."""
        with contextlib.suppress(ConnectionError):
            super().finish_request(request, client_address)
