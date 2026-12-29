from __future__ import annotations

import contextlib
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from reelskit.preview.server import PreviewServer
from support import touch

PROJECT = Path("work/projects/reel")
PAGE = f"{PROJECT.as_posix()}/film/index.html"


class PreviewTest(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        touch(PROJECT / "data" / "motion.json", json.dumps({"page": PAGE, "duration": 5}).encode())
        touch(PROJECT / "film" / "index.html", b"<!doctype html><head></head><body>hi</body>")
        touch(Path("secret.txt"), b"secret")
        self.server = PreviewServer(PROJECT)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def status(self, url: str, headers: dict[str, str] | None = None, body: bytes | None = None) -> int:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, body, headers or {})) as answer:
                return int(answer.status)
        except urllib.error.HTTPError as error:
            error.close()
            return error.code

    def test_server_listens_on_loopback_and_refuses_other_origins(self) -> None:
        address = self.server.address
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        self.assertEqual(self.status(f"{address}/state"), 200)
        self.assertEqual(self.status(f"{address}/state", {"Origin": "http://example.com"}), 403)
        self.assertEqual(self.status(f"{address}/state", {"Host": "example.com"}), 403)
        self.assertEqual(self.status(f"{address}/../../secret.txt"), 404)

    def test_only_the_preview_page_can_write(self) -> None:
        url = f"{self.server.address}/save"
        token = {"X-Reels-Token": self.server.token}
        self.assertEqual(self.status(url, token, b'{"t": 1}'), 403)
        self.assertEqual(self.status(url, {"Origin": self.server.address}, b'{"t": 1}'), 403)
        own = token | {"Origin": self.server.address}
        self.assertEqual(self.status(url, own, b'{"t": 99}'), 400)

    def test_film_has_its_own_origin_with_the_bridge_and_closed_files(self) -> None:
        film = self.server.preview.film
        assert film is not None
        self.assertNotEqual(film.origin, self.server.address)
        with urllib.request.urlopen(film.url) as answer:
            page = answer.read().decode()
            policy = answer.headers["Content-Security-Policy"]
        self.assertIn("postMessage", page)
        self.assertLess(page.index("<script>"), page.index("</head>"))
        self.assertIn(f"frame-ancestors {self.server.address}", policy)
        self.assertEqual(self.status(f"{film.origin}/secret.txt"), 403)
        self.assertEqual(self.status(film.url, {"Origin": self.server.address}), 403)

    def test_dragged_time_changes_only_its_digits_and_can_be_undone(self) -> None:
        captions = PROJECT / "data" / "captions.json"
        before = b'{\r\n  "captions": [ {"start": 0.3,   "end": 2.4, "text": "start: 9"} ]\r\n}\r\n'
        captions.write_bytes(before)
        own = {"X-Reels-Token": self.server.token, "Origin": self.server.address}

        def edit(field: str, value: float) -> int:
            change = {"index": 0, "field": field, "value": value}
            body = json.dumps({"track": "captions", "changes": [change]}).encode()
            return self.status(f"{self.server.address}/edit", own, body)

        self.assertEqual(edit("text", 1), 400)
        self.assertEqual(edit("end", 0.1), 400)
        self.assertEqual(edit("end", 99), 400)
        self.assertEqual(captions.read_bytes(), before)
        self.assertEqual(edit("start", 0.5), 200)
        self.assertEqual(captions.read_bytes(), before.replace(b'"start": 0.3', b'"start": 0.5'))
        self.assertEqual(self.status(f"{self.server.address}/undo", own, b"{}"), 200)
        self.assertEqual(captions.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
