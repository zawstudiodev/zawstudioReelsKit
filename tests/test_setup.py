from __future__ import annotations

import contextlib
import io
import tomllib
import unittest

from reelskit.agents import setup
from reelskit.agents.skills import SKILLS_DIR, discover, repository_root, skills_root
from reelskit.work_folder import work_folder
from support import ROOT


class SetupTests(unittest.TestCase):
    def test_folder_gets_work_and_skills_and_keeps_own_files(self) -> None:
        with work_folder() as root:
            own = root / ".gitignore"
            own.write_text("mine\n", encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                written = setup.prepare(root)
            self.assertTrue((root / "work" / "projects").is_dir())
            found, problems = discover(root)
            self.assertEqual((len(found), problems), (len(discover(ROOT)[0]), []))
            self.assertEqual(own.read_text(encoding="utf-8"), "mine\n")
            self.assertEqual((skills_root(root), repository_root(root)), (root, None))
            self.assertTrue(written)
            self.assertEqual(setup.prepare(root), [])

    def test_wheel_packs_the_skills_where_setup_looks(self) -> None:
        wheel = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["hatch"]["build"][
            "targets"
        ]["wheel"]
        self.assertEqual(wheel["sources"][SKILLS_DIR.as_posix()], f"reelskit/{setup.PACKED_SKILLS.as_posix()}")

    def test_publishing_workflow_stays_inactive(self) -> None:
        workflows = (ROOT / ".github" / "workflows").glob("*.yml")
        self.assertFalse([path for path in workflows if "pypi-publish" in path.read_text(encoding="utf-8")])


if __name__ == "__main__":
    unittest.main()
