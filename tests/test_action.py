from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shutil
import sys
import unittest
import unittest.mock as mock
from pathlib import Path

from reelskit.work_folder import work_folder
from support import ROOT

sys.path.insert(0, str(ROOT / "scripts"))

import action_run

REELS = [sys.executable, "-m", "reelskit"]


class ActionTests(unittest.TestCase):
    def test_every_used_action_is_pinned(self) -> None:
        used = re.findall(r"uses: (\S+)", (ROOT / "action.yml").read_text(encoding="utf-8"))
        self.assertTrue(used)
        self.assertTrue(all(re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", item) for item in used), used)

    def test_summary_and_error_lines_of_a_failed_check(self) -> None:
        with work_folder() as root:
            self.addCleanup(os.chdir, Path.cwd())
            os.chdir(root)
            shutil.copytree(ROOT / "templates" / "project", "film")
            Path("film/data/reel.json").write_text("{}", encoding="utf-8")
            out = io.StringIO()
            paths = {"PYTHONPATH": str(ROOT / "src"), "GITHUB_STEP_SUMMARY": str(root / "summary.md")}
            with mock.patch.dict(os.environ, paths), contextlib.redirect_stdout(out):
                code = action_run.run(Path("film"), "all", "draft", root / "out", "", REELS)
            summary = (root / "summary.md").read_text(encoding="utf-8")
            os.chdir(ROOT)
        self.assertEqual(code, 1)
        self.assertIn("::error title=reels::", out.getvalue())
        self.assertIn("Checks: failed", summary)

    def test_a_failed_margin_check_names_the_element_and_the_edge(self) -> None:
        with work_folder() as root:
            self.addCleanup(os.chdir, Path.cwd())
            os.chdir(root)
            shutil.copytree(ROOT / "templates" / "project", "film")
            reel = Path("film/data/reel.json")
            content = json.loads(reel.read_text(encoding="utf-8"))
            content["elements"][0]["x"] = 0
            reel.write_text(json.dumps(content), encoding="utf-8")
            out = io.StringIO()
            paths = {"PYTHONPATH": str(ROOT / "src"), "GITHUB_STEP_SUMMARY": str(root / "summary.md")}
            with mock.patch.dict(os.environ, paths), contextlib.redirect_stdout(out):
                code = action_run.run(Path("film"), "check", "draft", root / "out", "", REELS)
            os.chdir(ROOT)
        self.assertEqual(code, 1)
        self.assertIn("::error title=reels::title: left edge at 0 px, minimum is 130 px", out.getvalue())

    def test_annotation_stays_on_one_line(self) -> None:
        self.assertEqual(action_run.annotation("error", "50%\nx"), "::error title=reels::50%25%0Ax")

    def test_scenes_without_a_base_are_not_compared(self) -> None:
        self.assertIn("no base", action_run.changed_scenes(ROOT / "templates" / "project", ""))


if __name__ == "__main__":
    unittest.main()
