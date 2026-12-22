import tempfile
import unittest
from pathlib import Path

from reelskit.agents.skills import discover, parse_frontmatter
from reelskit.agents.sync import sync
from support import ROOT, touch

SKILL = b"---\nname: demo\ndescription: Demo skill.\n---\n"


class SkillTests(unittest.TestCase):
    def test_repository_skills_are_valid(self) -> None:
        skills, problems = discover(ROOT)
        self.assertEqual(problems, [])
        self.assertGreaterEqual(len(skills), 8)

    def test_folded_description_is_joined(self) -> None:
        fields = parse_frontmatter("---\nname: demo\ndescription: >-\n  first line\n  second line\n---\n# Title\n")
        self.assertEqual(fields, {"name": "demo", "description": "first line second line"})

    def test_missing_header_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            parse_frontmatter("no header")


class SyncTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        touch(self.root / ".agents" / "skills" / "demo" / "SKILL.md", SKILL)

    def test_skills_are_copied_for_claude_code(self) -> None:
        self.assertEqual(sync("claude-code", self.root), [self.root / ".claude" / "skills" / "demo"])
        self.assertEqual((self.root / ".claude" / "skills" / "demo" / "SKILL.md").read_bytes(), SKILL)

    def test_codex_needs_no_copy(self) -> None:
        self.assertEqual(sync("codex", self.root), [])

    def test_unknown_agent_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            sync("unknown", self.root)


if __name__ == "__main__":
    unittest.main()
