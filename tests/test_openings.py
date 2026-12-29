from __future__ import annotations

import contextlib
import io
import json
import subprocess
import tempfile
import unittest
import unittest.mock as mock
from pathlib import Path

from reelskit.cli import app
from reelskit.delivery import hook
from reelskit.project import openings
from reelskit.schema import SpecError
from support import touch

START = hook.Start((1.0,), 0.5, False, False, False, None)
TWO = [{"name": "ask", "params": {"title": "Why?"}}, {"name": "tell", "params": {"title": "Look"}}]


class OpeningsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.project = Path("work", "demo")
        touch(self.project / "data" / "film.json", b"{}")

    def write(self, listed: object) -> None:
        touch(self.project / openings.FILE, json.dumps({"openings": listed}).encode())

    def test_refuses_lists_that_cannot_be_compared(self) -> None:
        wrong = (TWO[:1], [TWO[0], TWO[0]], [TWO[0], {"name": "../x", "params": {"title": "a"}}], None)
        for listed in wrong:
            self.write(listed)
            with self.assertRaises(SpecError):
                openings.load(self.project)

    def test_renders_the_start_of_every_opening(self) -> None:
        self.write(TWO)
        given: list[object] = []

        def render(command: list[str], **_: object) -> subprocess.CompletedProcess[bytes]:
            values = Path(command[command.index("--params") + 1])
            given.append(json.loads(values.read_text(encoding="utf-8")))
            self.assertEqual(command[command.index("--to") + 1], "3")
            touch(Path(command[command.index("--out") + 1]))
            return subprocess.CompletedProcess(command, 0, b"", b"")

        said = io.StringIO()
        with (
            mock.patch("subprocess.run", side_effect=render),
            mock.patch.object(hook, "measure", return_value=START),
            mock.patch.object(hook, "save_strip", side_effect=lambda _, out: out),
            contextlib.redirect_stdout(said),
        ):
            self.assertEqual(app.main(["openings", str(self.project)]), 0)
        self.assertEqual(given, [opening["params"] for opening in TWO])
        self.assertIn("tell: moves in 50% of the time", said.getvalue())


if __name__ == "__main__":
    unittest.main()
