import json
import tempfile
import threading
import unittest
import unittest.mock as mock
from pathlib import Path
from typing import Any

from reelskit.integrations import outgoing
from reelskit.integrations.webhooks import make_server

SECRET = "s" * 32


class OutgoingTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "work").mkdir()
        self.warnings: list[str] = []
        self.received: list[dict[str, Any]] = []
        patcher = mock.patch.dict("os.environ", {"REELS_TEAM_TOKEN": SECRET})
        patcher.start()
        self.addCleanup(patcher.stop)

    def config(self, url: str, **more: object) -> None:
        hook = {"name": "team", "url": url, **more}
        (self.root / "work/webhooks.json").write_text(json.dumps({"webhooks": [hook]}), encoding="utf-8")

    def send(self, event: str = "finished") -> None:
        outgoing.send(event, "demo", "finished", 12.0, 30.04, self.warnings.append, self.root)

    def test_local_server_gets_a_correctly_signed_request(self) -> None:
        server = make_server("127.0.0.1", 0, SECRET.encode(), self.received.append)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        self.config(f"http://127.0.0.1:{server.server_address[1]}")
        self.send()
        data = {"project": "demo", "status": "finished", "length_s": 12.0, "seconds": 30.0}
        self.assertEqual(self.received, [{"type": "render.finished", "data": data}])
        self.assertEqual(self.warnings, [])

    def test_nothing_is_sent_without_the_file_or_the_event(self) -> None:
        with mock.patch.object(outgoing, "_post") as post:
            self.send()
            self.config("https://example.com", events=["failed"])
            self.send()
        post.assert_not_called()

    def test_tries_again_three_times_and_only_warns(self) -> None:
        self.config("https://example.com/secret-path")
        with mock.patch.object(outgoing, "_post", side_effect=OSError) as post, mock.patch("time.sleep"):
            self.send()
        self.assertEqual(post.call_count, 4)
        self.assertIn("not delivered", self.warnings[0])
        self.assertNotIn("secret-path", self.warnings[0])

    def test_refuses_plain_http_to_another_computer(self) -> None:
        self.config("http://example.com")
        with mock.patch.object(outgoing, "_post") as post:
            self.send()
        post.assert_not_called()
        self.assertIn("https://", self.warnings[0])

    def test_missing_token_only_warns(self) -> None:
        self.config("https://example.com")
        with mock.patch.dict("os.environ", {"REELS_TEAM_TOKEN": ""}):
            self.send()
        self.assertIn("REELS_TEAM_TOKEN", self.warnings[0])
