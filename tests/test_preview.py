from __future__ import annotations

import contextlib
import json
import tempfile
import threading
import unittest
import unittest.mock as mock
import urllib.error
import urllib.request
from pathlib import Path

from reelskit import __version__
from reelskit.preview.server import PreviewServer
from reelskit.preview.worker import Worker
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

    def test_a_draft_frame_leaves_no_file_behind(self) -> None:
        drawn: list[Path] = []

        def draw(second: float, out: Path) -> Path:
            touch(out, b"png")
            drawn.append(out)
            return out

        with mock.patch.object(self.server.preview, "frame", draw):
            self.assertEqual(self.server.preview.draft_frame(1), b"png")
            self.server.preview.draft_frame(1)
        self.assertNotEqual(drawn[0], drawn[1])
        self.assertFalse(any(path.exists() for path in drawn))

    def test_saving_a_frame_again_keeps_the_first_file(self) -> None:
        def draw(second: float, out: Path) -> Path:
            touch(out, b"png")
            return out

        with mock.patch.object(self.server.preview, "frame", draw):
            first = Path(self.server.preview.save_frame(1))
            second = Path(self.server.preview.save_frame(1))
        self.assertNotEqual(first, second)
        self.assertTrue(first.is_file() and second.is_file())

    def test_the_same_change_without_the_timeline_gives_the_same_project(self) -> None:
        captions = PROJECT / "data" / "captions.json"
        before = b'{"captions": [{"start": 1,  "end": 3.5, "text": "Hello"}]}\n'
        by_hand = before.replace(b"3.5", b"3")

        def files() -> dict[Path, bytes]:
            return {path: path.read_bytes() for path in PROJECT.rglob("*") if path.is_file()}

        def shown() -> tuple[float, int]:
            with urllib.request.urlopen(f"{self.server.address}/state") as answer:
                state = json.load(answer)
            return state["tracks"]["captions"][0]["end"], state["undo"]

        touch(captions, before)
        touch(captions, by_hand)
        edited = files()
        self.assertEqual(shown(), (3, 0))
        self.assertEqual(files(), edited)

        touch(captions, before)
        change = {"index": 0, "field": "end", "value": 3}
        self.server.preview.edit({"track": "captions", "changes": [change]})
        self.assertEqual(files(), edited)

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

    def test_waiting_process_runs_one_command_and_a_new_one_waits(self) -> None:
        worker = Worker()
        self.addCleanup(worker.close)
        worker.prepare()
        for _ in range(2):
            done = worker.run(["version"], 60)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn(__version__, done.stdout.decode())


if __name__ == "__main__":
    unittest.main()
