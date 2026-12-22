from __future__ import annotations

import base64
import sys
from collections.abc import Sequence
from typing import Any

from reelskit.motion.spec import MotionSpec

START_TIMEOUT_MS = 30_000
JPEG_QUALITY = 96
_WATCH_ERRORS = """
for (const type of ['error', 'unhandledrejection']) {
  addEventListener(type, (event) => { window.filmFailed ||= event instanceof ErrorEvent || type !== 'error' });
}
"""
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
        viewport = {"width": spec.width, "height": spec.height}
        self._page = self._browser.new_page(viewport=viewport, device_scale_factor=scale)
        self._page.on("pageerror", lambda error: self.errors.append(str(error)))
        self._page.on("requestfailed", lambda request: self.errors.append(f"{request.url}: {request.failure}"))
        self._page.add_init_script(_WATCH_ERRORS)
        self._page.goto(url, timeout=START_TIMEOUT_MS)
        try:
            self._page.wait_for_function("window.film !== undefined || window.filmFailed", timeout=START_TIMEOUT_MS)
            self._page.evaluate("if (window.film === undefined) throw new Error('window.film is missing')")
        except Exception as error:
            raise MotionError(f"the film page did not start: {'; '.join(self.errors) or error}") from error
        self._page.evaluate("window.film.ready")
        self._session = self._page.context.new_cdp_session(self._page)

    def shoot(self, time: float) -> bytes:
        self._page.evaluate("t => { window.film.seek(t) }", time)
        options = {"format": "jpeg", "quality": JPEG_QUALITY, "optimizeForSpeed": True}
        return base64.b64decode(self._session.send("Page.captureScreenshot", options)["data"])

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
