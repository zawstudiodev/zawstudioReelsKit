"""Compare three ways to capture frames of a page in Chromium: speed and pixels.

Run it with the ``motion`` extra: ``python scripts/capture_bench.py``. It opens no network address.
"""

from __future__ import annotations

import base64
import json
import subprocess
import time
from collections.abc import Callable
from typing import Any

FRAMES = 60
SIZES = {"1080p": 1.0, "4k": 2.0}
LAYOUT: Any = {"width": 1080, "height": 1920}
STAGE = """<div id="stage" drawable
style="position:relative;width:1080px;height:1920px;background:linear-gradient(#123,#456)">
<h1 style="position:absolute;top:300px;left:90px;font:700 120px sans-serif;color:#fff">Capture test</h1>
<div id="box" style="position:absolute;top:900px;width:300px;height:300px;border-radius:60px;background:#e63;
box-shadow:0 20px 60px #0008"></div></div>"""
CANVAS = """<canvas id="canvas" layoutsubtree content="drawable" width="1080" height="1920"
style="display:block;width:1080px;height:1920px">{}</canvas>"""
SEEK = """<script>window.seek = (frame) => { document.getElementById('box').style.transform =
`translateX(${frame * 12.5}px) rotate(${frame * 3}deg)`; };</script>"""
IN_CANVAS = """async ([frame, scale]) => {
  const canvas = document.getElementById('canvas'), stage = document.getElementById('stage');
  if (canvas.width !== 1080 * scale) { canvas.width = 1080 * scale; canvas.height = 1920 * scale; }
  window.seek(frame);
  await new Promise((done) => { canvas.onpaint = done; canvas.requestPaint(); });
  const context = canvas.getContext('2d');
  context.reset();
  context.drawElementImage(stage, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL('image/png').split(',')[1];
}"""

Capture = Callable[[int], bytes]


def build_page(canvas: bool) -> str:
    """Return the test page. Children of a canvas are only seen once drawn into it."""
    stage = CANVAS.format(STAGE) if canvas else STAGE
    head = '<!doctype html><meta charset="utf-8">'
    return f'{head}<body style="margin:0;width:1080px;height:1920px;overflow:hidden">{stage}{SEEK}'


def _clip(scale: float) -> dict[str, float]:
    return {"x": 0, "y": 0, **LAYOUT, "scale": scale}


def screenshot(page: Any, session: Any, scale: float) -> Capture:
    def capture(frame: int) -> bytes:
        page.evaluate("frame => window.seek(frame)", frame)
        answer = session.send(
            "Page.captureScreenshot", {"format": "png", "optimizeForSpeed": True, "clip": _clip(scale)}
        )
        return base64.b64decode(answer["data"])

    return capture


def in_canvas(page: Any, session: Any, scale: float) -> Capture:
    if not page.evaluate("'drawElementImage' in CanvasRenderingContext2D.prototype"):
        raise RuntimeError("this Chromium has no drawElementImage, also with the CanvasDrawElement feature")
    return lambda frame: base64.b64decode(page.evaluate(IN_CANVAS, [frame, scale]))


def measure(capture: Capture) -> tuple[float, list[bytes]]:
    capture(0)
    started = time.perf_counter()
    pictures = [capture(frame) for frame in range(FRAMES)]
    return FRAMES / (time.perf_counter() - started), pictures


def differing(first: list[bytes], second: list[bytes]) -> str:
    """Return the share of pixels that differ and the largest difference of one channel."""
    import numpy

    shares, largest = [], 0
    for one, two in zip(first, second, strict=True):
        a, b = _pixels(one), _pixels(two)
        if a.shape != b.shape:
            return f"other size {b.shape[1]}x{b.shape[0]}"
        delta = numpy.abs(a.astype(int) - b.astype(int))
        shares.append(float((delta.max(axis=2) > 0).mean()))
        largest = max(largest, int(delta.max()))
    return f"{max(shares):.2%} of pixels, at most {largest} of 255"


def _pixels(png: bytes) -> Any:
    import numpy

    width, height = int.from_bytes(png[16:20]), int.from_bytes(png[20:24])
    command = ["ffmpeg", "-v", "error", "-f", "image2pipe", "-i", "-", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(command, input=png, capture_output=True, check=True).stdout
    return numpy.frombuffer(raw, numpy.uint8).reshape(height, width, 3)


def _begin_frame(playwright: Any, scale: float) -> tuple[float, list[bytes]]:
    """``beginFrame`` needs its own browser flags and a target that was created for it."""
    flags = ["--enable-begin-frame-control", "--run-all-compositor-stages-before-draw", "--disable-threaded-animation"]
    flags += ["--disable-threaded-scrolling", "--disable-checker-imaging", "--disable-image-animation-resync"]
    browser = playwright.chromium.launch(args=[*flags, f"--force-device-scale-factor={scale:g}"])
    try:
        root = browser.new_browser_cdp_session()
        context = root.send("Target.createBrowserContext")["browserContextId"]
        options = {"url": "about:blank", "browserContextId": context, "enableBeginFrameControl": True, **LAYOUT}
        target = root.send("Target.createTarget", options)["targetId"]
        attached = root.send("Target.attachToTarget", {"targetId": target, "flatten": False})["sessionId"]
        answers: dict[int, dict[str, Any]] = {}

        def received(event: dict[str, Any]) -> None:
            message = json.loads(event["message"])
            if "id" in message:
                answers[message["id"]] = message

        root.on("Target.receivedMessageFromTarget", received)
        number = 0

        def send(method: str, params: dict[str, Any], pump: bool = False) -> dict[str, Any]:
            nonlocal number
            number += 1
            own = number
            message = json.dumps({"id": own, "method": method, "params": params})
            root.send("Target.sendMessageToTarget", {"sessionId": attached, "message": message})
            deadline = time.monotonic() + 15
            while own not in answers:
                if time.monotonic() > deadline:
                    raise RuntimeError(f"{method} did not answer")
                if pump:
                    send("HeadlessExperimental.beginFrame", {})
                else:
                    root.send("Browser.getVersion")
            answer = answers.pop(own)
            if "error" in answer:
                raise RuntimeError(f"{method}: {answer['error']['message']}")
            return dict(answer["result"])

        send("HeadlessExperimental.enable", {})
        metrics = {**LAYOUT, "deviceScaleFactor": scale, "mobile": False}
        send("Emulation.setDeviceMetricsOverride", metrics)
        frame_id = send("Page.getFrameTree", {})["frameTree"]["frame"]["id"]
        send("Page.setDocumentContent", {"frameId": frame_id, "html": build_page(canvas=False)})
        ticks = 0.0

        def capture(frame: int) -> bytes:
            nonlocal ticks
            send("Runtime.evaluate", {"expression": f"window.seek({frame})"})
            ticks += 1000 / 30
            options = {"format": "png", "optimizeForSpeed": True}
            params = {"frameTimeTicks": ticks, "interval": 1000 / 30, "screenshot": options}
            data = send("HeadlessExperimental.beginFrame", params).get("screenshotData")
            return base64.b64decode(data) if data else last[0]

        last = [b""]

        def kept(frame: int) -> bytes:
            last[0] = capture(frame)
            return last[0]

        kept(0)
        return measure(kept)
    finally:
        browser.close()


def main() -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        for size, scale in SIZES.items():
            reference: list[bytes] = []
            for name, way, flags in (
                ("screenshot", screenshot, []),
                ("beginFrame", None, []),
                ("HTML-in-Canvas", in_canvas, ["--enable-blink-features=CanvasDrawElement"]),
            ):
                browser = None
                try:
                    if way is None:
                        speed, pictures = _begin_frame(playwright, scale)
                    else:
                        browser = playwright.chromium.launch(args=flags)
                        page = browser.new_page(viewport=LAYOUT)
                        page.set_content(build_page(canvas=way is in_canvas))
                        session = page.context.new_cdp_session(page)
                        speed, pictures = measure(way(page, session, scale))
                    if len(set(_pixels(pictures[0]).flat)) < 2:
                        raise RuntimeError("the captured picture is one flat colour")
                    reference = reference or pictures
                    print(f"{size:6} {name:15} {speed:6.1f} fps, {differing(reference, pictures)}")
                except Exception as error:
                    print(f"{size:6} {name:15} does not work: {str(error).splitlines()[0]}")
                finally:
                    if browser is not None:
                        browser.close()
        browser = playwright.chromium.launch()
        print(f"Chromium {browser.version}")
        browser.close()


if __name__ == "__main__":
    main()
