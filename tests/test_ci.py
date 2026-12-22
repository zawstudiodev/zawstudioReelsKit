import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from reelskit import ci
from reelskit.project import workspace
from support import touch


class PrivacyCheckTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_tracked_private_files_fail_the_check(self) -> None:
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        touch(root / workspace.WORK / "secret.txt")
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        self.assertTrue(ci.check_privacy(root).ok)
        subprocess.run(["git", "add", "-f", "work/secret.txt"], cwd=root, check=True, capture_output=True)
        self.assertFalse(ci.check_privacy(root).ok)

    def test_missing_git_is_not_an_error(self) -> None:
        with patch("reelskit.ci.shutil.which", return_value=None):
            self.assertTrue(ci.check_privacy(Path()).ok)


class EmptyRepositoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_missing_projects_and_assets_are_not_errors(self) -> None:
        self.assertTrue(ci.check_projects(self.root).ok)
        self.assertTrue(ci.check_assets(self.root).ok)

    def test_missing_skills_folder_fails(self) -> None:
        self.assertFalse(ci.check_skills(self.root).ok)


if __name__ == "__main__":
    unittest.main()
