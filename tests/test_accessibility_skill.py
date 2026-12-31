from __future__ import annotations

import re
import unittest

from support import ROOT

SKILL = ROOT / ".agents" / "skills" / "reel-accessibility-review" / "SKILL.md"
REPORT = ROOT / "docs" / "accessibility-examples.md"


def rows(text: str, heading: str) -> list[list[str]]:
    section = text.split(f"\n## {heading}\n")[1].split("\n## ")[0]
    lines = [line for line in section.splitlines() if line.startswith("|")]
    return [[cell.strip() for cell in line.strip("|").split("|")] for line in lines[2:]]


class AccessibilitySkillTests(unittest.TestCase):
    def test_every_point_has_a_source_with_a_link(self) -> None:
        text = SKILL.read_text(encoding="utf-8")
        links = set(re.findall(r"^\[([\w-]+)\]: \S+$", text, re.MULTILINE))
        for heading in ("Measured by a tool", "Judged by a person"):
            points = rows(text, heading)
            self.assertTrue(points)
            for cells in points:
                with self.subTest(cells[0]):
                    used = re.findall(r"\]\[([\w-]+)\]", cells[-1])
                    self.assertTrue(used)
                    self.assertLessEqual(set(used), links)

    def test_the_report_has_a_row_for_every_example_film(self) -> None:
        films = {folder.name for folder in (ROOT / "examples").iterdir() if (folder / "data" / "reel.json").is_file()}
        report = REPORT.read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r"^\| `([\w-]+)` \|", report, re.MULTILINE)), films)


if __name__ == "__main__":
    unittest.main()
