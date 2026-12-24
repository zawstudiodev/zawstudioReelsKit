from __future__ import annotations

import contextlib
import hashlib
import hmac
import io
import json
import socket
import time
from collections.abc import Buffer, Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, override

from reelskit.loopback import LoopbackServer

SIGNATURE_HEADER = "X-Reels-Signature"
TOLERANCE_S = 300
MAX_BODY_BYTES = 64 * 1024
REQUEST_LIMIT_S = 5.0
CLOSE_LIMIT_S = 1.0
ALLOWED_TYPES = frozenset({"project.created", "render.started", "render.finished", "asset.updated"})


class WebhookError(ValueError):
    """Invalid webhook payload."""

    status = 400


class RequestTimeoutError(WebhookError):
    """Request that did not arrive completely in time."""

    status = 408


class SignatureError(WebhookError):
    """Missing, stale or wrong webhook signature."""

    status = 401


def sign(secret: bytes, body: bytes, timestamp: int) -> str:
    """Return the signature header: HMAC-SHA256 over ``<timestamp>.<body>``."""
    mac = hmac.new(secret, f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={mac}"


def verify(secret: bytes, body: bytes, header: str, now: int | None = None, tolerance: int = TOLERANCE_S) -> None:
    """Check the signature in constant time and reject stale timestamps to block replays."""
    parts = dict(item.split("=", 1) for item in header.split(",") if "=" in item)
    try:
        timestamp = int(parts["t"])
        received = parts["v1"]
    except KeyError, ValueError:
        raise SignatureError("missing or malformed signature header") from None
    current = int(time.time()) if now is None else now
    if abs(current - timestamp) > tolerance:
        raise SignatureError("the signature is outside the time window (possible replay)")
    expected = sign(secret, body, timestamp).split("v1=", 1)[1]
    if not hmac.compare_digest(expected.encode(), received.encode(errors="replace")):
        raise SignatureError("the signature does not match")


def parse_event(body: bytes) -> dict[str, Any]:
    try:
        event = json.loads(body)
    except ValueError, RecursionError:
        raise WebhookError("the body is not valid JSON") from None
    if not isinstance(event, dict) or str(event.get("type")) not in ALLOWED_TYPES or "data" not in event:
        raise WebhookError("unknown event type or missing data field")
    return event


class RequestReader(io.RawIOBase):
    """Read from a client with one limit for everything, so that sending byte by byte does not extend it.

    A connection that the client broke off reads as the end of the data.
    """

    def __init__(self, connection: socket.socket, limit_s: float) -> None:
        super().__init__()
        self._connection = connection
        self._limit_s = limit_s
        self._end = time.monotonic() + limit_s

    @override
    def readable(self) -> bool:
        return True

    @override
    def readinto(self, buffer: Buffer, /) -> int:
        try:
            remaining = self._end - time.monotonic()
            if remaining <= 0:
                raise TimeoutError
            self._connection.settimeout(remaining)
            return self._connection.recv_into(buffer)
        except TimeoutError:
            raise RequestTimeoutError(f"the whole request must arrive within {self._limit_s:g} s") from None
        except ConnectionError:
            return 0


class WebhookHandler(BaseHTTPRequestHandler):
    request_limit_s: float = REQUEST_LIMIT_S
    secret: bytes = b""
    on_event: Callable[[dict[str, Any]], None] = staticmethod(lambda event: None)

    def do_POST(self) -> None:
        header = self.headers.get("Content-Length", "0")
        if not header.isdecimal():
            self._reply(400, "invalid Content-Length header")
            return
        length = int(header)
        if length > MAX_BODY_BYTES:
            self._reply(413, "the body is too large")
            return
        body = self.rfile.read(length)
        try:
            verify(self.secret, body, self.headers.get(SIGNATURE_HEADER, ""))
            event = parse_event(body)
        except WebhookError as error:
            self._reply(error.status, str(error))
            return
        self.on_event(event)
        self._reply(202, "accepted")

    @override
    def log_message(self, format: str, *args: object) -> None:
        return

    @override
    def setup(self) -> None:
        super().setup()
        self.rfile.close()
        self.rfile = io.BufferedReader(RequestReader(self.connection, self.request_limit_s))

    @override
    def handle(self) -> None:
        try:
            super().handle()
        except RequestTimeoutError as error:
            self.requestline = self.request_version = ""
            self._reply(error.status, str(error))

    @override
    def finish(self) -> None:
        """Read the rest for a moment, because closing with unread bytes can destroy the answer on its way."""
        super().finish()
        with contextlib.suppress(OSError, RequestTimeoutError):
            self.connection.shutdown(socket.SHUT_WR)
            unread = RequestReader(self.connection, CLOSE_LIMIT_S)
            while unread.read(MAX_BODY_BYTES):
                pass

    @override
    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        with contextlib.suppress(OSError):
            super().send_error(code, message, explain)

    def _reply(self, status: int, message: str) -> None:
        payload = json.dumps({"status": message}, ensure_ascii=False).encode()
        with contextlib.suppress(OSError):
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(payload)


class LoopbackServerV6(LoopbackServer):
    address_family = socket.AF_INET6


def make_server(
    host: str,
    port: int,
    secret: bytes,
    on_event: Callable[[dict[str, Any]], None],
) -> ThreadingHTTPServer:
    if host not in LOOPBACK:
        raise ValueError(f"the receiver only binds to {', '.join(LOOPBACK)}; use a proxy for external access")
    handler = type(
        "BoundWebhookHandler",
        (WebhookHandler,),
        {"secret": secret, "on_event": staticmethod(on_event)},
    )
    return LOOPBACK[host]((host, port), handler)


LOOPBACK = {"127.0.0.1": LoopbackServer, "localhost": LoopbackServer, "::1": LoopbackServerV6}
