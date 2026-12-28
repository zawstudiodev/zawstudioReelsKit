"""The teleprompter page and the small server that shows it. The page holds everything, so it needs no internet."""

from __future__ import annotations

import html
import json
import socket
from base64 import b64encode
from collections.abc import Mapping
from hashlib import sha256
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from string import Template
from typing import override

from reelskit.loopback import LoopbackServer

TEMPLATE = Path(__file__).parent
LOCAL = "127.0.0.1"
EVERY_ADDRESS = "0.0.0.0"
UNUSED_ADDRESS = ("192.0.2.1", 9)
IDLE_S = 10


def _hash(part: str) -> str:
    return f"'sha256-{b64encode(sha256(part.encode()).digest()).decode()}'"


def build(project: str, data: Mapping[str, object]) -> str:
    """Return the page with its style, script and text inside. Its policy refuses every request."""
    page, style, script = ((TEMPLATE / name).read_text("utf-8") for name in ("page.html", "page.css", "page.js"))
    rules = ("default-src 'none'", f"script-src {_hash(script)}", f"style-src {_hash(style)}", "base-uri 'none'")
    text = json.dumps(data)
    for char in "<>&":
        text = text.replace(char, f"\\u{ord(char):04x}")
    return Template(page).substitute(
        policy="; ".join((*rules, "form-action 'none'")),
        project=html.escape(project),
        style=style,
        script=script,
        data=text,
    )


class PageServer(LoopbackServer):
    """Serves one page at one path. ``hosts`` limits the names in the request, so no other site can read it."""

    daemon_threads = True

    def __init__(self, address: tuple[str, int], page: str, path: str, *, local_only: bool) -> None:
        super().__init__(address, _Handler)
        self.page, self.path = page.encode(), path
        self.hosts = {f"{name}:{self.server_port}" for name in (LOCAL, "localhost")} if local_only else set()


class _Handler(BaseHTTPRequestHandler):
    server: PageServer
    timeout = IDLE_S

    def do_GET(self) -> None:
        hosts = self.server.hosts
        if self.path != self.server.path or (hosts and self.headers.get("Host") not in hosts):
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(self.server.page)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(self.server.page)

    @override
    def log_message(self, format: str, *args: object) -> None:
        pass


def network_address() -> str:
    """Return the address of this computer in its own network. Nothing is sent to find it."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(UNUSED_ADDRESS)
            address = str(probe.getsockname()[0])
    except OSError:
        address = socket.gethostbyname(socket.gethostname())
    if address.startswith(("127.", "0.")):
        raise RuntimeError("no network address found, connect this computer to the same Wi-Fi as the phone")
    return address
