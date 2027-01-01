from __future__ import annotations

import contextlib
import io
import json
import os
import unittest
import unittest.mock as mock
from collections.abc import Mapping
from pathlib import Path

from reelskit.cli.app import main
from reelskit.integrations import pexels
from reelskit.integrations.tokens import Token
from reelskit.project import assets, workspace
from reelskit.project.licenses import read_license
from reelskit.work_folder import work_folder

PHOTO = {
    "id": 7,
    "width": 10,
    "height": 20,
    "url": "https://www.pexels.com/photo/7/",
    "photographer": "A <Person>",
    "photographer_url": "https://www.pexels.com/@person",
    "src": {"original": "https://images.pexels.com/7.jpeg", "medium": "https://images.pexels.com/7-small.jpeg"},
}
KEY = "k" * 32


class Fake:
    def __init__(self) -> None:
        self.asked: list[tuple[str, bool]] = []

    def __call__(self, url: str, token: Token | None = None) -> tuple[bytes, Mapping[str, str]]:
        self.asked.append((url, token is not None))
        if url.startswith(f"{pexels.API}/search"):
            return json.dumps({"photos": [PHOTO]}).encode(), {"X-Ratelimit-Remaining": "99"}
        if url.startswith(pexels.API):
            return json.dumps(PHOTO).encode(), {}
        return url.encode(), {}


class StockTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = work_folder()
        self.root = folder.__enter__()
        self.addCleanup(folder.__exit__, None, None, None)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(self.root)
        self.fake = Fake()
        for patcher in (
            mock.patch.object(pexels, "fetch", self.fake),
            mock.patch.dict(os.environ, {"REELS_PEXELS_TOKEN": KEY}),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_command(self, *arguments: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = main(list(arguments))
        return code, out.getvalue()

    def test_nothing_is_requested_before_the_terms_are_accepted(self) -> None:
        with mock.patch("builtins.input", return_value="n"):
            code, text = self.run_command("stock", "search", "coffee")
        self.assertEqual((code, self.fake.asked), (2, []))
        self.assertIn("Terms of Pexels", text)

    def test_search_then_add_writes_a_complete_entry(self) -> None:
        code, text = self.run_command("stock", "search", "coffee", "--yes")
        self.assertEqual(code, 0, text)
        sheet = (self.root / "work/stock/search.html").read_text(encoding="utf-8")
        self.assertIn("A &lt;Person&gt;", sheet)
        self.assertIn("requests left this month: 99", text)

        code, text = self.run_command("stock", "add", "7")
        self.assertEqual(code, 0, text)
        [record] = assets.load_manifest(self.root / workspace.ASSETS)
        self.assertEqual((record.path, record.license), ("photos/pexels-7.jpeg", "Pexels License"))
        self.assertEqual((record.source, record.extra["author"]), (PHOTO["url"], "A <Person>"))
        self.assertIn("downloaded", record.extra)
        self.assertTrue(read_license(record.license).known)
        self.assertEqual([keyed for url, keyed in self.fake.asked if not url.startswith(pexels.API)], [False, False])
        self.assertNotIn(KEY, text)

        code, text = self.run_command("stock", "add", "7")
        self.assertEqual(code, 2)
        self.assertIn("listed already", text)

    def test_missing_key_and_unknown_id(self) -> None:
        self.assertIn("add --kind", self.run_command("stock", "add", "1")[1])
        with mock.patch.dict(os.environ, {"REELS_PEXELS_TOKEN": ""}):
            self.assertIn("REELS_PEXELS_TOKEN", self.run_command("stock", "search", "a", "--yes")[1])
        self.assertEqual(self.fake.asked, [])

    def test_quiet_shows_the_terms_before_they_are_recorded(self) -> None:
        code, text = self.run_command("--quiet", "stock", "search", "coffee", "--yes")
        self.assertEqual(code, 0, text)
        self.assertIn("Terms of Pexels", text)
        self.assertNotIn("requests left", text)

    def test_a_file_without_an_author_is_not_added(self) -> None:
        for missing in ({"photographer": None}, {"photographer": " "}, {"photographer_url": ""}):
            with self.subTest(missing), mock.patch.dict(PHOTO, missing):
                code, text = self.run_command("stock", "add", "7", "--kind", "photo", "--yes")
                self.assertEqual(code, 2, text)
                self.assertIn("named no author", text)
                self.assertEqual(assets.load_manifest(self.root / workspace.ASSETS), [])

    def test_video_takes_the_smallest_file_that_fills_the_frame(self) -> None:
        files = [
            {"file_type": "video/mp4", "width": side, "height": side // 2, "link": str(side)}
            for side in (960, 3840, 1920)
        ]
        self.assertEqual(pexels._video_file(files), "1920")


if __name__ == "__main__":
    unittest.main()
