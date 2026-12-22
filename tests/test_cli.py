import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.app import main
from reelskit.project import workspace


class CommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.output = self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.errors = self.enterContext(contextlib.redirect_stderr(io.StringIO()))

    def test_init_builds_the_private_workspace(self) -> None:
        self.assertEqual(main(["init", "test-reel"]), 0)
        self.assertEqual([path.name for path in Path().iterdir()], ["work"])
        self.assertTrue((workspace.PROJECTS / "test-reel" / "video").is_dir())
        self.assertTrue((workspace.ASSETS / "fonts").is_dir())
        self.assertEqual(main(["check", str(workspace.PROJECTS / "test-reel")]), 0)

    def test_init_accepts_another_projects_folder(self) -> None:
        self.assertEqual(main(["init", "test-reel", "--projects-root", "elsewhere"]), 0)
        self.assertEqual([path.name for path in Path().iterdir()], ["elsewhere"])

    def test_check_fails_for_a_missing_project(self) -> None:
        self.assertEqual(main(["check", "missing"]), 1)
        self.assertIn("[FAIL] missing file", self.errors.getvalue())

    def test_render_explains_a_missing_spec(self) -> None:
        self.assertEqual(main(["render", "missing"]), 2)
        self.assertIn("no motion.json or film.json", self.errors.getvalue())

    def test_recommendation_explains_itself_and_respects_the_project(self) -> None:
        main(["init", "match", "--content", "sport"])
        project = str(workspace.PROJECTS / "match")
        self.assertEqual(main(["recommend", project]), 0)
        self.assertRegex(self.output.getvalue(), r"fps +60 +60 +recommended")
        self.assertEqual(main(["recommend", project, "--content", "brand"]), 0)
        self.assertRegex(self.output.getvalue(), r"fps +30 +30 +recommended")

    def test_recommend_needs_an_existing_project(self) -> None:
        self.assertEqual(main(["recommend", "missing"]), 2)
        self.assertIn("no such project", self.errors.getvalue())

    def test_profiles_list_every_choice(self) -> None:
        self.assertEqual(main(["profiles"]), 0)
        for name in ("gaming", "talking-head", "4k", "master", "youtube"):
            self.assertIn(name, self.output.getvalue())

    def test_events_are_empty_at_first(self) -> None:
        self.assertEqual(main(["events"]), 0)
        self.assertEqual(self.output.getvalue(), "No events.\n")


class ConsoleTests(unittest.TestCase):
    def test_status_labels_are_plain_text(self) -> None:
        self.assertEqual(console.status(True, "x"), "[OK] x")
        self.assertEqual(console.status(False, "x"), "[FAIL] x")

    def test_table_aligns_columns(self) -> None:
        lines = console.table(("A", "Bb"), [("xxx", "1"), ("y", "22")]).splitlines()
        self.assertEqual(lines, ["A    Bb", "---  --", "xxx  1", "y    22"])


if __name__ == "__main__":
    unittest.main()
