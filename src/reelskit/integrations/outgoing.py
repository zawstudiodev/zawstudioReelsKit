"""Sends signed webhooks when a render ends, to the addresses in ``work/webhooks.json``."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from email.message import Message
from pathlib import Path
from typing import IO, override
from urllib.parse import urlsplit

from reelskit.integrations.tokens import load_token
from reelskit.integrations.webhooks import LOOPBACK, SIGNATURE_HEADER, sign
from reelskit.project import workspace
from reelskit.schema import SpecError, build, read_object

CONFIG = workspace.WORK / "webhooks.json"
TYPES = {"finished": "render.finished", "failed": "render.failed", "check": "render.checked"}
RETRIES = 3
RETRY_DELAYS_S = (1.0, 2.0, 4.0)
TIMEOUT_S = 5.0

Warn = Callable[[str], None]


@dataclass(frozen=True, slots=True)
class Hook:
    """One address. ``name`` chooses the key in ``REELS_<NAME>_TOKEN``."""

    name: str
    url: str
    events: tuple[str, ...] = tuple(TYPES)


@dataclass(frozen=True, slots=True)
class _Config:
    webhooks: tuple[Hook, ...]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would send the signed body to an address that the user never wrote down."""

    @override
    def redirect_request(
        self, req: urllib.request.Request, fp: IO[bytes], code: int, msg: str, headers: Message, newurl: str
    ) -> None:
        return None


def _problem(hook: Hook) -> str:
    address = urlsplit(hook.url)
    local = address.hostname in LOOPBACK
    if address.scheme != "https" and not (address.scheme == "http" and local):
        return "the url must start with https://, plain http:// works only for this computer"
    if not address.hostname or address.username or address.password:
        return "the url needs a host and cannot hold a user name or a password"
    if unknown := sorted(set(hook.events) - set(TYPES)):
        return f"unknown events {', '.join(unknown)}, use {', '.join(TYPES)}"
    return ""


def load(path: Path) -> tuple[Hook, ...]:
    hooks = build(_Config, read_object(path), path.name).webhooks
    if found := [f"{path.name}: {hook.name}: {problem}" for hook in hooks if (problem := _problem(hook))]:
        raise SpecError(found)
    return hooks


def _post(hook: Hook, body: bytes, secret: bytes) -> None:
    headers = {"Content-Type": "application/json", SIGNATURE_HEADER: sign(secret, body, int(time.time()))}
    request = urllib.request.Request(hook.url, data=body, headers=headers, method="POST")
    handlers: list[urllib.request.BaseHandler] = [_NoRedirect()]
    if urlsplit(hook.url).hostname in LOOPBACK:
        handlers.append(urllib.request.ProxyHandler({}))
    with urllib.request.build_opener(*handlers).open(request, timeout=TIMEOUT_S):
        pass


def _deliver(hook: Hook, body: bytes, warn: Warn) -> None:
    secret = load_token(hook.name).value.encode()
    for attempt in range(RETRIES + 1):
        try:
            _post(hook, body, secret)
            return
        except Exception as error:
            refused = isinstance(error, urllib.error.HTTPError) and error.code < 500 and error.code not in (408, 429)
            if refused or attempt == RETRIES:
                reason = f"HTTP {error.code}" if isinstance(error, urllib.error.HTTPError) else type(error).__name__
                warn(f"webhook {hook.name} was not delivered after {attempt + 1} attempts: {reason}")
                return
            time.sleep(RETRY_DELAYS_S[attempt])


def send(
    event: str, project: str, status: str, length_s: float | None, seconds: float, warn: Warn, root: Path | None = None
) -> None:
    """Tell every address that asked for this event. Nothing here can fail the command that calls it.

    The body holds only the name of the project, the status, the length of the film and the time of the render.
    """
    path = (root or Path.cwd()) / CONFIG
    if not path.is_file():
        return
    data = {"project": project, "status": status, "length_s": length_s, "seconds": round(seconds, 1)}
    body = json.dumps({"type": TYPES[event], "data": data}, ensure_ascii=False).encode()
    try:
        hooks = load(path)
    except (OSError, ValueError) as error:
        warn(f"no webhook was sent: {error}")
        return
    for hook in hooks:
        if event not in hook.events:
            continue
        try:
            _deliver(hook, body, warn)
        except Exception as error:
            warn(f"webhook {hook.name} was not sent: {error}")
