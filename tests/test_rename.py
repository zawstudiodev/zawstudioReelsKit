from __future__ import annotations

import contextlib
import json
import unittest
from pathlib import Path

from reelskit.cli.app import main
from reelskit.work_folder import work_folder


class RenameTests(unittest.TestCase):
    def project(self) -> Path:
        project = Path("work/projects/old-name")
        (project / "data").mkdir(parents=True)
        (project / "data/reel.json").write_text('{"slug": "old-name"}', encoding="utf-8")
        page = {"page": "work/projects/old-name/film/index.html", "note": "my-old-name/x"}
        (project / "data/motion.json").write_text(json.dumps(page), encoding="utf-8")
        (project / "status.json").write_text('{"status": "review"}', encoding="utf-8")
        return project

    def test_renames_the_folder_and_its_paths(self) -> None:
        with work_folder() as root, contextlib.chdir(root):
            project = self.project()
            self.assertEqual(main(["rename", "old-name", "new-name"]), 0)
            renamed = project.with_name("new-name")
            self.assertFalse(project.exists())
            page = json.loads((renamed / "data/motion.json").read_text(encoding="utf-8"))
            self.assertEqual(page, {"page": "work/projects/new-name/film/index.html", "note": "my-old-name/x"})
            self.assertIn('"slug": "new-name"', (renamed / "data/reel.json").read_text(encoding="utf-8"))
            self.assertTrue((renamed / "status.json").is_file())

    def test_refuses_a_taken_name_a_wrong_name_and_no_project(self) -> None:
        with work_folder() as root, contextlib.chdir(root):
            project = self.project()
            project.with_name("taken").mkdir()
            for names in (("old-name", "taken"), ("old-name", "Wrong Name"), ("missing", "new-name")):
                self.assertEqual(main(["rename", *names]), 2, names)
            self.assertTrue((project / "data").is_dir())


if __name__ == "__main__":
    unittest.main()
