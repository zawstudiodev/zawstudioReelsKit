from __future__ import annotations

import contextlib
import tempfile
import unittest
from pathlib import Path

from reelskit.cli import todo
from support import touch


class TodoTest(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.project = Path("work", "demo")
        touch(self.project / "brief.md", b"Offer: [to be completed]\n")

    def test_lists_what_is_missing_and_writes_nothing(self) -> None:
        before = sorted(Path.cwd().rglob("*"))
        found = "\n".join(todo.missing(self.project, ("all",)))
        for part in ("brief.md: 1 marked", "no film file", "never checked", "no post text", "not approved"):
            self.assertIn(part, found)
        self.assertEqual(sorted(Path.cwd().rglob("*")), before)

    def test_a_broken_film_file_is_one_more_line(self) -> None:
        touch(self.project / "data" / "film.json", b"{")
        found = "\n".join(todo.missing(self.project, ("all",)))
        self.assertIn("cannot be read", found)
        self.assertIn("not approved", found)

    def test_reports_the_missing_film_and_cover(self) -> None:
        touch(self.project / "data" / "film.json", b"{}")
        found = "\n".join(todo.missing(self.project, ("all",)))
        self.assertIn("no film, run `reels render", found)
        self.assertIn("no cover", found)


if __name__ == "__main__":
    unittest.main()
