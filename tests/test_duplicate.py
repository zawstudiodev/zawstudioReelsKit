import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from reelskit.cli.app import main
from reelskit.project import workspace
from reelskit.project.duplicate import copy_project
from reelskit.project.scaffold import scaffold
from support import touch


class CopyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.output = self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.errors = self.enterContext(contextlib.redirect_stderr(io.StringIO()))
        self.old = scaffold(workspace.PROJECTS, "old")

    def test_the_sources_are_copied_without_results(self) -> None:
        for name in ("video/clip.mp4", "brief.md", "out/old.mp4", "out/versions/old-v01.mp4", ".hidden"):
            touch(self.old / name, b"mine")
        new = copy_project(self.old, workspace.PROJECTS, "new")
        self.assertEqual((new / "video" / "clip.mp4").read_bytes(), b"mine")
        self.assertEqual((new / "brief.md").read_bytes(), b"mine")
        self.assertEqual(list((new / "out").iterdir()), [])
        self.assertFalse((new / ".hidden").exists())

    def test_the_status_of_the_source_is_not_copied(self) -> None:
        self.assertEqual(main(["status", "old", "published"]), 0, self.errors.getvalue())
        new = copy_project(self.old, workspace.PROJECTS, "new")
        self.assertFalse((new / "status.json").exists())

    def test_paths_and_the_slug_point_to_the_new_project(self) -> None:
        touch(self.old / "film" / "style.css", b"url(/work/projects/old/assets/a.ttf) url(work/projects/older/b)")
        new = copy_project(self.old, workspace.PROJECTS, "new")
        motion = json.loads((new / "data" / "motion.json").read_text(encoding="utf-8"))
        self.assertEqual(motion["page"], "work/projects/new/film/index.html")
        self.assertEqual(json.loads((new / "data" / "reel.json").read_text(encoding="utf-8"))["slug"], "new")
        style = (new / "film" / "style.css").read_bytes()
        self.assertEqual(style, b"url(/work/projects/new/assets/a.ttf) url(work/projects/older/b)")

    def test_the_copy_passes_the_check(self) -> None:
        self.assertEqual(main(["copy", "old", "new"]), 0, self.errors.getvalue())
        self.assertIn("project created: ", self.output.getvalue())
        self.assertEqual(main(["check", "work/projects/new"]), 0, self.errors.getvalue())

    def test_a_folder_is_accepted_as_the_source(self) -> None:
        self.assertEqual(main(["copy", "work/projects/old", "new", "--projects-root", "other"]), 0)
        self.assertTrue(Path("other/new/data/reel.json").is_file())

    def test_a_wrong_source_or_name_changes_nothing(self) -> None:
        cases = {
            ("missing", "new"): "no such project: ",
            ("old", "old"): "project already exists: ",
            ("old", "New One"): "a slug may contain only ",
        }
        for (source, name), message in cases.items():
            with self.subTest(source=source, name=name):
                self.errors.truncate(0)
                self.assertEqual(main(["copy", source, name]), 2)
                self.assertIn(message, self.errors.getvalue())
        self.assertEqual([folder.name for folder in workspace.PROJECTS.iterdir()], ["old"])

    def test_a_copy_inside_the_source_is_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, "is inside"):
            copy_project(self.old, self.old / "assets", "new")

    def test_a_failed_copy_leaves_no_folder(self) -> None:
        with patch("shutil.copy2", side_effect=OSError("disk full")), self.assertRaises(OSError):
            copy_project(self.old, workspace.PROJECTS, "new")
        self.assertFalse((workspace.PROJECTS / "new").exists())
