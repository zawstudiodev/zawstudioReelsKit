from __future__ import annotations

import base64
import sys
from collections.abc import Sequence
from typing import Any

from reelskit.motion.spec import MotionSpec

START_TIMEOUT_MS = 30_000
READY_TIMEOUT_MS = START_TIMEOUT_MS
JPEG_QUALITY = 96
CAPTURE_ATTEMPTS = 5
CAPTURE_PAUSE_MS = 200
_WATCH_ERRORS = """
for (const type of ['error', 'unhandledrejection']) {
  addEventListener(type, (event) => { window.filmFailed ||= event instanceof ErrorEvent || type !== 'error' });
}
"""
_READY = """limit => Promise.race([
  Promise.resolve(window.film.ready).then(() => true),
  new Promise((resolve) => setTimeout(resolve, limit, false)),
])"""
_BROWSER_ARGS = ["--ignore-gpu-blocklist", "--force-color-profile=srgb"]
_WINDOWS_GPU_ARGS = ["--use-angle=d3d11", "--enable-gpu"]


class MotionError(RuntimeError):
    """Raised when an animated film cannot be rendered."""


class Camera:
    """Headless browser tab that captures the film at arbitrary times."""

    def __init__(self, playwright: Any, url: str, spec: MotionSpec, scale: float = 1.0) -> None:
        arguments = _BROWSER_ARGS + (_WINDOWS_GPU_ARGS if sys.platform == "win32" else [])
        self.errors: list[str] = []
        self._browser = playwright.chromium.launch(args=arguments)
        try:
            self._start(url, spec, scale)
        except Exception:
            self._browser.close()
            raise

    def _open_files(self) -> str:
        """Name the files that the page still waits for."""
        addresses = ", ".join(sorted({request.url for request in self._open_requests}))
        return f"Check the requests that are still open: {addresses}" if addresses else ""

    def _load(self, url: str) -> None:
        try:
            self._page.goto(url, timeout=START_TIMEOUT_MS)
        except Exception as error:
            reason = str(error).partition("\n")[0]
            raise MotionError(f"the film page did not start: {reason} {self._open_files()}".rstrip()) from error

    def _wait_until_ready(self) -> None:
        try:
            if self._page.evaluate(_READY, READY_TIMEOUT_MS):
                return
            hint = self._open_files() or "No request is open, so check the promises in ready"
            reason = f"window.film.ready did not finish within {READY_TIMEOUT_MS / 1000:g} s. {hint}"
        except Exception as error:
            reason = str(error)
        if not any(known in reason for known in self.errors):
            self.errors.append(reason)
        raise MotionError(reason)

    def _start(self, url: str, spec: MotionSpec, scale: float) -> None:
        viewport = {"width": spec.width, "height": spec.height}
        self._page = self._browser.new_page(viewport=viewport, device_scale_factor=scale)
        self._page.on("pageerror", lambda error: self.errors.append(str(error)))
        self._page.on("requestfailed", lambda request: self.errors.append(f"{request.url}: {request.failure}"))
        self._page.add_init_script(_WATCH_ERRORS)
        self._open_requests: set[Any] = set()
        self._page.on("request", self._open_requests.add)
        self._page.on("requestfinished", self._open_requests.discard)
        self._page.on("requestfailed", self._open_requests.discard)
        self._load(url)
        try:
            self._page.wait_for_function("window.film !== undefined || window.filmFailed", timeout=START_TIMEOUT_MS)
            self._page.evaluate("if (window.film === undefined) throw new Error('window.film is missing')")
            self._wait_until_ready()
        except Exception as error:
            raise MotionError(f"the film page did not start: {'; '.join(self.errors) or error}") from error
        self._clip = {"x": 0, "y": 0, **viewport, "scale": scale}
        self._session = self._page.context.new_cdp_session(self._page)

    def _screenshot(self, time: float, options: dict[str, Any]) -> bytes:
        """Capture one moment. Chrome ignores the device scale here, so the clip sets the output size.

        Chrome sometimes refuses a single screenshot, so a refused one is taken again after a short pause.
        """
        try:
            self._page.evaluate("t => { window.film.seek(t) }", time)
        except Exception as error:
            raise MotionError(f"the film page failed at {time:g} s: {error}") from error
        for attempt in range(1, CAPTURE_ATTEMPTS + 1):
            try:
                answer = self._session.send("Page.captureScreenshot", options | {"clip": self._clip})
                return base64.b64decode(answer["data"])
            except Exception as error:
                if attempt == CAPTURE_ATTEMPTS:
                    raise MotionError(f"the browser cannot capture {time:g} s of the film: {error}") from error
                self._page.wait_for_timeout(CAPTURE_PAUSE_MS)
        raise AssertionError("unreachable")

    def shoot(self, time: float) -> bytes:
        return self._screenshot(time, {"format": "jpeg", "quality": JPEG_QUALITY, "optimizeForSpeed": True})

    def photograph(self, time: float) -> bytes:
        """Capture one moment as a lossless PNG."""
        return self._screenshot(time, {"format": "png"})

    def expose(self, times: Sequence[float]) -> list[bytes]:
        """Capture the samples of one frame. Equal first and last samples mean that nothing moves in between."""
        first = self.shoot(times[0])
        if len(times) == 1:
            return [first]
        last = self.shoot(times[-1])
        if first == last:
            return [first] * len(times)
        return [first, *map(self.shoot, times[1:-1]), last]

    def close(self) -> None:
        """Close the browser and raise the first error reported by the page."""
        self._browser.close()
        if self.errors:
            raise MotionError(self.errors[0])
