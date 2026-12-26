import contextlib
import tempfile
import unittest
from pathlib import Path

from reelskit.project import workspace
from reelskit.project.config import check_project
from reelskit.project.setup import FIRST_PROJECT, projects, set_up
from support import touch


class SetUpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.films = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve() / "my films" / "2026"

    def test_new_folder_gets_a_first_project_that_can_be_rendered(self) -> None:
        self.assertEqual(set_up(self.films), workspace.PROJECTS / FIRST_PROJECT)
        self.assertEqual(projects(self.films), [FIRST_PROJECT])
        with contextlib.chdir(self.films):
            self.assertEqual(check_project(workspace.PROJECTS / FIRST_PROJECT), [])

    def test_second_run_changes_nothing(self) -> None:
        set_up(self.films)
        brief = touch(self.films / workspace.PROJECTS / FIRST_PROJECT / "brief.md", b"my brief")
        rule = touch(self.films / workspace.WORK / ".gitignore", b"out/\n")
        self.assertIsNone(set_up(self.films))
        self.assertEqual((brief.read_bytes(), rule.read_bytes()), (b"my brief", b"out/\n"))

    def test_folder_with_projects_gets_no_sample(self) -> None:
        touch(self.films / workspace.PROJECTS / "summer" / "brief.md")
        self.assertIsNone(set_up(self.films))
        self.assertEqual(projects(self.films), ["summer"])

    def test_git_ignores_the_folder_in_every_repository(self) -> None:
        set_up(self.films)
        self.assertEqual((self.films / workspace.WORK / ".gitignore").read_text(encoding="utf-8"), "*\n")


if __name__ == "__main__":
    unittest.main()
