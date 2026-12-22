"""Check that a release tag, the package version and the changelog agree."""

from __future__ import annotations

import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def problems(tag: str, root: Path = ROOT) -> list[str]:
    version = tag.removeprefix("v")
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    module = (root / "src/reelskit/__init__.py").read_text(encoding="utf-8")
    changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    found: list[str] = []
    if not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
        found.append(f"the tag {tag} does not look like v1.2.3")
    if project != version:
        found.append(f"pyproject.toml has version {project}, the tag needs {version}")
    if f'__version__ = "{version}"' not in module:
        found.append(f"src/reelskit/__init__.py does not have version {version}")
    if not re.search(rf"^## \[{re.escape(version)}\]", changelog, re.MULTILINE):
        found.append(f"CHANGELOG.md has no section [{version}]")
    return found


def main(arguments: list[str]) -> int:
    if len(arguments) != 1:
        print("usage: release_check.py <tag>", file=sys.stderr)
        return 2
    found = problems(arguments[0])
    for problem in found:
        print(f"::error title=Release::{problem}")
    if not found:
        print(f"{arguments[0]} is ready to release")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
