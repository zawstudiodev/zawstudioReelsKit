from __future__ import annotations

import os
import re
import struct
import subprocess
import sys
import time
import unittest
from pathlib import Path
from statistics import median
from typing import Any

from playwright.sync_api import Error, Page, sync_playwright

from live_support import SYSTEM_FONTS, LiveTestCase, raw_picture

LIMIT_S = 1.0
BETWEEN_SAVES_MS = 2000
PAGE = '<!DOCTYPE html><html><body><script src="film.js"></script></body></html>'
FILM = """window.film = { ready: true, seek(t) {
  document.body.style.background = '%s';
  document.body.dataset.second = t.toFixed(2);
} };"""
RED, BLUE = "rgb(255, 0, 0)", "rgb(0, 0, 255)"
SERVE = """
import _thread, sys, threading
from reelskit.cli.app import main

threading.Thread(target=lambda: (sys.stdin.read(), _thread.interrupt_main()), daemon=True).start()
sys.exit(main(sys.argv[1:]))
"""
CENTRE_OF_STILL = """() => {
  const still = document.getElementById('still');
  if (!still.complete || !still.naturalWidth) return null;
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 1;
  const pen = canvas.getContext('2d');
  pen.drawImage(still, 10, 10, 1, 1, 0, 0, 1, 1);
  return Array.from(pen.getImageData(0, 0, 1, 1).data.slice(0, 3));
}"""


class PreviewBrowserTests(LiveTestCase):
    def start(self, project: Path) -> str:
        command = [sys.executable, "-c", SERVE, "preview", str(project)]
        environment = os.environ | {"PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}
        pipe = subprocess.PIPE
        server = subprocess.Popen(command, cwd=self.root, env=environment, stdin=pipe, stdout=pipe, encoding="utf-8")
        self.addCleanup(self.stop, server)
        assert server.stdout is not None
        found = re.search(r"http://127\.0\.0\.1:\d+", server.stdout.readline())
        assert found
        return found[0]

    def stop(self, server: subprocess.Popen[str]) -> None:
        server.communicate(timeout=30)
        self.assertEqual(server.returncode, 0)

    def open(self, address: str) -> Page:
        playwright = sync_playwright().start()
        self.addCleanup(playwright.stop)
        browser = playwright.chromium.launch()
        self.addCleanup(browser.close)
        page = browser.new_page()
        page.goto(address)
        return page

    def until(self, page: Page, value: str, wanted: Any, seconds: float = 30) -> float:
        started = time.monotonic()
        found = None
        while time.monotonic() - started < seconds:
            try:
                found = page.evaluate(value) if value.startswith("()") else self.in_film(page, value)
            except Error:
                found = None
            if found == wanted:
                return time.monotonic() - started
            page.wait_for_timeout(20)
        self.fail(f"{found!r} instead of {wanted!r} after {seconds} s")

    def in_film(self, page: Page, value: str) -> Any:
        return page.frame_locator("#film").locator("body").evaluate(value, timeout=100)

    def save_png(self, page: Page, project: Path) -> Path:
        page.click("#save")
        page.wait_for_function("() => document.getElementById('note').textContent.startsWith('Saved ')")
        saved = self.root / page.inner_text("#note").removeprefix("Saved ")
        self.assertEqual(saved.parent.resolve(), (project / "out").resolve())
        head = saved.read_bytes()[:24]
        self.assertEqual((head[:8], struct.unpack(">II", head[16:24])), (b"\x89PNG\r\n\x1a\n", (720, 1280)))
        return saved

    def test_animated_film_reloads_within_a_second_at_the_same_moment_and_saves_the_frame(self) -> None:
        self.reels("init", "animated")
        project = self.root / "work/projects/animated"
        self.write("work/projects/animated/film/index.html", PAGE)
        self.write("work/projects/animated/film/film.js", FILM % "#FF0000")
        data = project / "data/motion.json"
        data.write_text(
            data.read_text(encoding="utf-8").replace("templates/project", "work/projects/animated"), "utf-8"
        )
        page = self.open(self.start(project))
        background = "body => getComputedStyle(body).backgroundColor"
        self.until(page, background, RED)
        page.fill("#time", "2")
        self.until(page, "body => body.dataset.second", "2.00")

        times = []
        for color, shown in (("#0000FF", BLUE), ("#FF0000", RED), ("#0000FF", BLUE)):
            page.wait_for_timeout(BETWEEN_SAVES_MS)
            self.write("work/projects/animated/film/film.js", FILM % color)
            times.append(self.until(page, background, shown))
            self.until(page, "body => body.dataset.second", "2.00")

        print("animated film, saved change visible after", ", ".join(f"{taken:.2f} s" for taken in times))
        self.assertLess(median(times), LIMIT_S)
        red, green, blue = raw_picture(self.save_png(page, project), 0, (1, 1), pixels="rgb24")
        self.assertGreater(blue, 200)
        self.assertLess(max(red, green), 60)

    def test_text_film_shows_a_saved_change_within_a_second_and_saves_the_frame(self) -> None:
        self.reels("init", "text")
        project = self.root / "work/projects/text"
        (project / "data/motion.json").unlink()
        font = next((Path(path) for path in SYSTEM_FONTS if Path(path).is_file()), None)
        if font is None:
            self.skipTest("no system font")
        (self.root / "font.ttf").write_bytes(font.read_bytes())
        film: dict[str, Any] = {
            "duration_s": 4,
            "fps": 30,
            "size": [1080, 1920],
            "background": "#FF0000",
            "font": "font.ttf",
            "scenes": [{"start": 0, "end": 4, "text": "Preview", "size": 90, "y": 800}],
        }
        self.write("work/projects/text/data/film.json", film)
        page = self.open(self.start(project))
        red_still = "() => { const found = (%s)(); return found && found[0] > 200 && found[2] < 60; }"
        blue_still = "() => { const found = (%s)(); return found && found[2] > 200 && found[0] < 60; }"
        self.until(page, red_still % CENTRE_OF_STILL, True)

        times = []
        for color, shown in (("#0000FF", blue_still), ("#FF0000", red_still), ("#0000FF", blue_still)):
            page.wait_for_timeout(BETWEEN_SAVES_MS)
            self.write("work/projects/text/data/film.json", film | {"background": color})
            times.append(self.until(page, shown % CENTRE_OF_STILL, True))

        print("text film, saved change visible after", ", ".join(f"{taken:.2f} s" for taken in times))
        self.assertLess(median(times), LIMIT_S)
        red, green, blue = raw_picture(self.save_png(page, project), 0, (1, 1), pixels="rgb24")
        self.assertGreater(blue, 200)
        self.assertLess(max(red, green), 60)


if __name__ == "__main__":
    unittest.main()
