from __future__ import annotations

import contextlib
import threading
import unittest
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

from live_support import LiveTestCase, run
from reelskit.preview.server import PreviewServer

PAGE = '<!DOCTYPE html><html><body><script src="film.js"></script></body></html>'
FILM = "window.film = { ready: true, duration: 4, seek() {} };"
SLOW_FILM = """window.film = { duration: 4, seek() {} };
window.film.ready = new Promise((done) => setTimeout(done, 1500));"""
CAPTIONS = (
    b"{\r\n"
    b'  "captions": [\r\n'
    b'    {"start": 0.5,   "end": 2, "text": "start: 9"},\r\n'
    b'    { "start": 2, "end": 3.5, "text": "Second" }\r\n'
    b"  ]\r\n"
    b"}\r\n"
)


class TimelineBrowserTests(LiveTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.reels("init", "dragged")
        self.project = self.root / "work/projects/dragged"
        self.write("work/projects/dragged/film/index.html", PAGE)
        self.write("work/projects/dragged/film/film.js", FILM)
        data = self.project / "data/motion.json"
        data.write_text(data.read_text("utf-8").replace("templates/project", "work/projects/dragged"), "utf-8")
        self.captions = self.project / "data/captions.json"
        self.captions.write_bytes(CAPTIONS)
        self.git("init", "-q")
        self.git("config", "core.autocrlf", "false")
        self.git("config", "user.name", "test")
        self.git("config", "user.email", "test@example.com")
        self.git("add", ".")
        self.git("commit", "-qm", "project")

    def git(self, *arguments: str) -> str:
        result = run("git", *arguments, cwd=self.project)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def open(self, *, film_ready: bool = True) -> Page:
        self.enterContext(contextlib.chdir(self.root))
        server = PreviewServer(Path("work/projects/dragged"))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        playwright = sync_playwright().start()
        self.addCleanup(playwright.stop)
        browser = playwright.chromium.launch()
        self.addCleanup(browser.close)
        page = browser.new_page()
        page.add_init_script("addEventListener('message', (e) => { if (e.data.ready) window.filmReady = true; })")
        page.goto(server.address)
        page.wait_for_selector('.edge[title="captions 1: end"]')
        if film_ready:
            page.wait_for_function("() => window.filmReady")
        return page

    def test_drag_survives_a_film_that_gets_ready_while_the_button_is_down(self) -> None:
        self.write("work/projects/dragged/film/film.js", SLOW_FILM)
        self.git("commit", "-qam", "slow film")
        page = self.open(film_ready=False)

        self.drag(page, "captions 2: end", -0.5, held_ms=2500)

        self.assertEqual(self.captions.read_bytes(), CAPTIONS.replace(b'"end": 3.5', b'"end": 3'))

    def drag(self, page: Page, edge: str, seconds: float, held_ms: int = 0) -> None:
        """Move an edge with the mouse by a part of the four seconds of the film."""
        handle = page.locator(f'.edge[title="{edge}"]')
        box = handle.bounding_box()
        lane = handle.locator("xpath=../..").bounding_box()
        assert box and lane
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + seconds / 4 * lane["width"], y, steps=8)
        page.wait_for_timeout(held_ms)
        with page.expect_response(lambda answer: answer.url.endswith("/edit")) as answer:
            page.mouse.up()
        self.assertTrue(answer.value.ok, answer.value.text())
        page.wait_for_function("() => !document.getElementById('undo').disabled")

    def test_dragged_caption_lands_in_the_file_and_nothing_else_changes(self) -> None:
        page = self.open()

        self.drag(page, "captions 2: end", -0.5)

        dragged = CAPTIONS.replace(b'"end": 3.5', b'"end": 3')
        self.assertEqual(self.captions.read_bytes(), dragged)
        status = self.git("status", "--porcelain", "--untracked-files=all")
        self.assertEqual(status.split(), ["M", "data/captions.json"])
        self.assertEqual(self.git("diff", "--numstat").split(), ["1", "1", "data/captions.json"])

        with page.expect_response(lambda answer: answer.url.endswith("/undo")):
            page.click("#undo")
        self.assertEqual(self.captions.read_bytes(), CAPTIONS)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_dragged_border_of_two_captions_moves_both_times(self) -> None:
        page = self.open()

        self.drag(page, "captions 1: end", 0.5)

        dragged = CAPTIONS.replace(b'"end": 2,', b'"end": 2.5,').replace(b'"start": 2,', b'"start": 2.5,')
        self.assertEqual(self.captions.read_bytes(), dragged)
        self.assertEqual(self.git("diff", "--numstat").split(), ["2", "2", "data/captions.json"])


if __name__ == "__main__":
    unittest.main()
