import re
import tomllib
import unittest
from pathlib import PurePosixPath

from support import ROOT

PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def _version(text: str) -> tuple[int, ...]:
    return tuple(map(int, text.split(".")))


class ContextTests(unittest.TestCase):
    """Docker sends only the files that ``.dockerignore`` allows, so private files cannot get into an image."""

    def setUp(self) -> None:
        first, *rules = (ROOT / ".dockerignore").read_text(encoding="utf-8").split()
        self.assertEqual(first, "*")
        self.allowed = {PurePosixPath(rule[1:]) for rule in rules if rule.startswith("!")}

    def test_only_code_and_public_files_are_allowed(self) -> None:
        self.assertEqual([str(path) for path in self.allowed if not (ROOT / path).exists()], [])
        self.assertLessEqual(
            {path.parts[0] for path in self.allowed},
            {".agents", ".gitignore", "LICENSE", "docker", "docs", "pyproject.toml", "src", "templates"},
        )

    def test_everything_that_the_package_needs_is_allowed(self) -> None:
        packed = PROJECT["tool"]["hatch"]["build"]["targets"]["wheel"]["only-include"]
        for name in [*packed, PROJECT["project"]["readme"], "docker/requirements.txt", "docker/build.txt"]:
            with self.subTest(name):
                self.assertTrue(any(PurePosixPath(name).is_relative_to(path) for path in self.allowed))


class RequirementTests(unittest.TestCase):
    def test_fixed_versions_fit_the_packages_for_animations(self) -> None:
        listed = (ROOT / "docker" / "requirements.txt").read_text(encoding="utf-8")
        fixed = {name: _version(version) for name, version in re.findall(r"^([\w-]+)==([\d.]+)", listed, re.MULTILINE)}
        for requirement in PROJECT["project"]["optional-dependencies"]["motion"]:
            name, least = requirement.split(">=")
            with self.subTest(name):
                self.assertGreaterEqual(fixed[name], _version(least))


if __name__ == "__main__":
    unittest.main()
