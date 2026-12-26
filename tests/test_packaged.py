import re
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from reelskit import packaged
from support import ROOT, touch

LINK = re.compile(r"\]\(([^)]+)\)")


class ManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def inside(self, prefix: Path) -> None:
        prefix.mkdir(parents=True, exist_ok=True)
        self.enterContext(mock.patch.object(sys, "prefix", str(prefix)))

    def test_plain_environment_uses_pip(self) -> None:
        self.inside(self.root / "venv")
        self.assertEqual(packaged.manager(), "")
        self.assertEqual(packaged.add_extra("motion"), 'python -m pip install "reelskit[motion]"')

    def test_tool_is_installed_again_with_both_extras(self) -> None:
        for name, receipt, command in (
            ("uv", "uv-receipt.toml", "uv tool install"),
            ("pipx", "pipx_metadata.json", "pipx install --force"),
        ):
            with self.subTest(name=name):
                touch(self.root / name / receipt)
                self.inside(self.root / name)
                self.assertEqual(packaged.manager(), name)
                self.assertEqual(packaged.add_extra("motion"), f'{command} "reelskit[motion]"')
                self.assertEqual(packaged.add_extra("other"), f'{command} "reelskit[motion,other]"')

    def test_folder_of_a_package_manager_uses_its_own_python(self) -> None:
        touch(self.root / "python" / "reels-bundle.txt")
        self.inside(self.root / "python")
        self.assertEqual(packaged.manager(), "bundle")
        self.assertEqual(packaged.add_extra("other"), f'"{sys.executable}" -m pip install "reelskit[other]"')

    def test_one_run_of_uvx_leads_to_an_installation(self) -> None:
        self.inside(self.root / "archive-v0" / "Xy12")
        self.assertEqual(packaged.manager(), "uvx")
        self.assertEqual(packaged.add_extra("motion"), 'uv tool install "reelskit[motion]"')


class PackageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]

    def test_name_and_command_for_uvx_are_the_same(self) -> None:
        self.assertEqual(self.project["name"], packaged.NAME)
        self.assertEqual(self.project["scripts"][packaged.NAME], self.project["scripts"]["reels"])

    def test_page_on_pypi_links_only_to_full_addresses(self) -> None:
        page = (ROOT / self.project["readme"]).read_text(encoding="utf-8")
        links = LINK.findall(page)
        self.assertTrue(links)
        self.assertEqual([link for link in links if not link.startswith("https://")], [])
        self.assertIn('uv tool install "reelskit[motion]"', page)


if __name__ == "__main__":
    unittest.main()
