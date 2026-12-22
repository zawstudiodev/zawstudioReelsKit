import tempfile
import unittest
from pathlib import Path

from support import load_script, touch

release_check = load_script("release_check")


class ReleaseCheckTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        touch(self.root / "pyproject.toml", b'[project]\nversion = "1.2.0"\n')
        touch(self.root / "src/reelskit/__init__.py", b'__version__ = "1.2.0"\n')
        touch(self.root / "CHANGELOG.md", b"# Changelog\n\n## [Unreleased]\n\n## [1.2.0] - 2026-12-22\n")

    def test_matching_versions_pass(self) -> None:
        self.assertEqual(release_check.problems("v1.2.0", self.root), [])

    def test_every_place_with_another_version_is_named(self) -> None:
        found = " ".join(release_check.problems("v1.3.0", self.root))
        for place in ("pyproject.toml", "__init__.py", "CHANGELOG.md"):
            self.assertIn(place, found)

    def test_tag_must_be_a_full_version(self) -> None:
        self.assertIn("does not look like", release_check.problems("v1.2", self.root)[0])


if __name__ == "__main__":
    unittest.main()
