import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from reelskit.cli.app import main
from reelskit.project import workspace
from reelskit.project.status import read_status, save_status
from reelskit.schema import SpecError
from support import touch


class StatusTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.project = workspace.PROJECTS / "promo"
        touch(self.project / "brief.md")

    def run_reels(self, *options: str) -> tuple[int, str]:
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = main(list(options))
        return code, output.getvalue()

    def test_status_is_saved_and_read(self) -> None:
        self.assertIsNone(read_status(self.project))
        save_status(self.project, "review")
        self.assertEqual(read_status(self.project), "review")

    def test_unknown_status_in_the_file_is_refused(self) -> None:
        touch(self.project / "status.json", b'{"status": "done"}')
        with self.assertRaises(SpecError):
            read_status(self.project)

    def test_set_by_name_or_folder_and_filter_the_list(self) -> None:
        touch(workspace.PROJECTS / "other" / "brief.md")
        for name in ("promo", self.project.as_posix()):
            self.assertEqual(self.run_reels("status", name, "approved")[0], 0)
        listed = json.loads(self.run_reels("list", "--status", "approved", "--json")[1])["data"]["projects"]
        self.assertEqual([(item["name"], item["owner_status"]) for item in listed], [("promo", "approved")])
        self.assertIn("Status", self.run_reels("list")[1])
        self.assertIn("No projects with the status draft in 2.", self.run_reels("list", "--status", "draft")[1])

    def test_unknown_project_is_refused(self) -> None:
        code, output = self.run_reels("status", "gone", "draft")
        self.assertEqual(code, 2)
        self.assertIn("no such project: gone", output)
        self.assertFalse(Path("gone").exists())


if __name__ == "__main__":
    unittest.main()
