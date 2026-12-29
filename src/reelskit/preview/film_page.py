"""Serves an animated film to the preview, on an origin of its own.

The page of a film can come from somebody else. A separate origin keeps it away from the pages and requests of the
preview, with which it talks only through messages.
"""

from __future__ import annotations

import io
import json
import re
from collections.abc import Callable
from functools import partial
from http import HTTPStatus
from pathlib import Path
from typing import Any, BinaryIO, cast, override
from urllib.parse import quote

from reelskit.loopback import LoopbackServer
from reelskit.motion.camera import _FREEZE_CHANCE, _SHAPE
from reelskit.motion.server import FileHandler, FilmServer
from reelskit.motion.spec import MotionSpec
from reelskit.project import params, theme, watermark

_HEAD = re.compile(rb"<head\b[^>]*>|<!doctype[^>]*>", re.IGNORECASE)
_BRIDGE = """
(() => {
  const home = %s;
  const send = (message) => parent.postMessage(message, home);
  addEventListener('message', (event) => {
    if (event.origin !== home || event.source !== parent || !Number.isFinite(event.data?.seek)) return;
    try { window.film?.seek(event.data.seek); } catch (error) { send({ error: String(error.message ?? error) }); }
  });
  addEventListener('error', (event) => send({ error: event.message || 'a file of the film did not load' }), true);
  const wait = setInterval(() => {
    if (window.film?.seek === undefined) return;
    clearInterval(wait);
    Promise.resolve(window.film.ready).then(
      () => send({ ready: true, duration: window.film.duration, cues: window.filmCues?.list() ?? [] }),
      (error) => send({ error: String(error?.message ?? error) }),
    );
  }, 50);
})();
"""


def scripts(spec: MotionSpec, home: str, folder: Path) -> str:
    """Return what a render gives to a page before it runs, and the bridge to the preview."""
    found = [_FREEZE_CHANCE]
    if brand := theme.page_script(folder):
        found.append(brand)
    if mark := theme.load(folder).watermark:
        found.append(watermark.page_script(mark, spec.ratio))
    if spec.params:
        found.append(params.page_script(spec.params))
    shape = {"width": spec.width, "height": spec.height, "ratio": spec.ratio.name, "fps": spec.fps}
    found += [_SHAPE % json.dumps(shape), _BRIDGE % json.dumps(home)]
    return "".join("<script>" + script.replace("</", "<\\/") + "</script>" for script in found)


class _PageHandler(FileHandler):
    def __init__(self, *args: Any, page: Callable[[], tuple[str, str, str]], **options: Any) -> None:
        self._page = page
        super().__init__(*args, **options)

    @override
    def parse_request(self) -> bool:
        if not super().parse_request():
            return False
        own = f"127.0.0.1:{cast('LoopbackServer', self.server).server_port}"
        if self.headers.get("Host") != own or self.headers.get("Origin") not in (None, f"http://{own}"):
            self.send_error(HTTPStatus.FORBIDDEN, "another origin")
            return False
        return True

    @override
    def end_headers(self) -> None:
        _, _, policy = self._page()
        self.send_header("Content-Security-Policy", policy)
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    @override
    def send_head(self) -> BinaryIO | None:
        path, added, _ = self._page()
        if self.path.partition("?")[0] != path:
            return super().send_head()
        content = Path(str(self.translate_path(self.path))).read_bytes()
        found = _HEAD.search(content)
        place = found.end() if found else 0
        content = content[:place] + added.encode() + content[place:]
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        return io.BytesIO(content)


class PreviewFilm:
    """The film server of the preview. ``show`` takes the settings again after a change."""

    def __init__(self, root: Path, spec: MotionSpec, home: str) -> None:
        self._home, self._root = home, root
        self._prepare(spec)
        self._server = FilmServer(root, spec, partial(_PageHandler, page=lambda: self._state))
        self.origin = self._server.address
        self.url = f"{self._server.address}{self._state[0]}"

    def _prepare(self, spec: MotionSpec) -> None:
        sources = " ".join(["'self' 'unsafe-inline' 'unsafe-eval' data: blob:", *spec.allow_network])
        policy = f"default-src {sources}; frame-ancestors {self._home}"
        path = "/" + quote(Path(spec.page).as_posix())
        self._state = (path, scripts(spec, self._home, self._root), policy)

    def show(self, spec: MotionSpec) -> None:
        self._server.show(self._root, spec)
        self._prepare(spec)
        self.url = f"{self._server.address}{self._state[0]}"

    def close(self) -> None:
        self._server.close()
