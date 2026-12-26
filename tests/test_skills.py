import codecs
import re
import shutil
import tempfile
import textwrap
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from reelskit.agents import skills as skills_module
from reelskit.agents.skills import PACKED_SKILLS, SKILLS_DIR, discover, parse_frontmatter, skills_folder
from reelskit.agents.sync import KIT_FILE, RECORD_NAME, TARGETS, sync
from reelskit.packaged import FILES
from reelskit.standards import POLISH_READING_SPEED_CPS, READING_SPEED_CPS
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

    def test_docs_list_every_skill_once(self) -> None:
        names = sorted(skill.name for skill in discover(ROOT)[0])
        table = (ROOT / "docs" / "skills.md").read_text(encoding="utf-8")
        self.assertEqual(sorted(re.findall(r"^\|[^|]+\| \[`([a-z-]+)`\]", table, re.MULTILINE)), names)
        self.assertIn(f"{len(names)} [agent skills](docs/skills.md)", (ROOT / "README.md").read_text(encoding="utf-8"))

    def test_every_block_style_is_joined(self) -> None:
        for style in (">", ">-", ">+", "|", "|-", "|+"):
            with self.subTest(style):
                fields = parse_frontmatter(f'---\nname: demo\ndescription: {style}\n  "One" text\n  and "two"\n---\n')
                self.assertEqual(fields["description"], '"One" text and "two"')

    def test_quotes_are_removed(self) -> None:
        for value, text in (
            ('"demo"', "demo"),
            ("'demo'", "demo"),
            ("'it''s a: demo'", "it's a: demo"),
            (r'"a \"demo\" \\ skill"', r'a "demo" \ skill'),
            ('"first line\n  second line"', "first line second line"),
            ('"demo" skill', '"demo" skill'),
            ("'", "'"),
        ):
            with self.subTest(value):
                self.assertEqual(parse_frontmatter(f"---\nname: {value}\n---\n"), {"name": text})

    def test_file_with_a_byte_order_mark_is_read(self) -> None:
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        touch(root / ".agents" / "skills" / "demo" / "SKILL.md", codecs.BOM_UTF8 + SKILL)
        skills, problems = discover(root)
        self.assertEqual(([skill.description for skill in skills], problems), (["Demo skill."], []))

    def test_empty_block_counts_as_a_missing_description(self) -> None:
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        touch(root / ".agents" / "skills" / "demo" / "SKILL.md", b"---\nname: demo\ndescription: >\n---\n")
        self.assertEqual(discover(root)[1], ["demo: missing description"])

    def test_missing_header_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            parse_frontmatter("no header")


class HookWriterTests(unittest.TestCase):
    HOOK_S = 2
    WORDS = range(3, 7)
    KINDS = 10
    ROWS = 3
    ROW_LENGTH = 13

    def setUp(self) -> None:
        self.text = (ROOT / SKILLS_DIR / "reel-hook-writer" / "SKILL.md").read_text(encoding="utf-8")

    def test_reading_limits_are_the_ones_of_the_captions_check(self) -> None:
        text = " ".join(self.text.split())
        self.assertIn(f"divided by {READING_SPEED_CPS}, or by {POLISH_READING_SPEED_CPS} in Polish", text)
        english, polish = self.HOOK_S * READING_SPEED_CPS, self.HOOK_S * POLISH_READING_SPEED_CPS
        self.assertIn(f"at most {english} characters in English and {polish} in Polish", text)
        self.assertIn(f"About {self.ROW_LENGTH} characters fill the safe width", text)

    def test_examples_can_be_read_in_time_and_fit_in_three_rows(self) -> None:
        section = self.text.partition("## Ten kinds")[2].partition("\n## ")[0]
        table = [line.strip("|").split("|") for line in section.splitlines() if line.startswith("|")]
        examples = [[cell.strip() for cell in row] for row in table[2:]]
        self.assertEqual(len({kind for kind, *_ in examples}), self.KINDS)
        for _, english, polish, _ in examples:
            for line, speed in ((english, READING_SPEED_CPS), (polish, POLISH_READING_SPEED_CPS)):
                with self.subTest(line):
                    self.assertIn(len(line.split()), self.WORDS)
                    self.assertLessEqual(len(line) / speed, self.HOOK_S)
                    self.assertLessEqual(len(textwrap.wrap(line, self.ROW_LENGTH)), self.ROWS)


class PackedSkillsTests(unittest.TestCase):
    def test_build_packs_the_skills_where_the_code_looks_for_them(self) -> None:
        wheel = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["hatch"]["build"]
        wheel = wheel["targets"]["wheel"]
        self.assertIn(SKILLS_DIR.as_posix(), wheel["only-include"])
        self.assertEqual(wheel["sources"][SKILLS_DIR.as_posix()], ("reelskit" / PACKED_SKILLS).as_posix())

    def test_clone_comes_before_the_packed_skills(self) -> None:
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        package = root / "site-packages" / "reelskit"
        packed = package / PACKED_SKILLS
        packed.mkdir(parents=True)
        for folder in (SKILLS_DIR, Path("src/reelskit"), Path("docs")):
            (root / "clone" / folder).mkdir(parents=True)
        with mock.patch.object(skills_module, "__file__", str(package / "agents" / "skills.py")):
            self.assertEqual(skills_folder(root), packed)
            self.assertEqual(skills_folder(root / "clone" / "docs"), root / "clone" / SKILLS_DIR)

    def test_every_file_of_the_kit_that_a_skill_names_is_in_the_repository(self) -> None:
        for path in (ROOT / SKILLS_DIR).rglob("*.md"):
            for name in KIT_FILE.findall(path.read_text(encoding="utf-8")):
                with self.subTest(skill=path.parent.name, name=name):
                    self.assertTrue((ROOT / name.partition("#")[0]).exists())


class SyncTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.root / ".agents" / "skills"
        self.target = self.root / ".claude" / "skills"
        touch(self.source / "demo" / "SKILL.md", SKILL)

    def test_skills_are_copied_for_claude_code(self) -> None:
        self.assertEqual(sync("claude-code", self.root).copied, [self.target / "demo"])
        self.assertEqual((self.target / "demo" / "SKILL.md").read_bytes(), SKILL)

    def test_codex_needs_no_copy(self) -> None:
        self.assertEqual(sync("codex", self.root), ([], []))

    def test_renamed_skill_leaves_no_old_copy(self) -> None:
        sync("claude-code", self.root)
        (self.source / "demo").rename(self.source / "fresh")
        touch(self.source / "fresh" / "SKILL.md", SKILL.replace(b"name: demo", b"name: fresh"))
        self.assertEqual(sync("claude-code", self.root), ([self.target / "fresh"], [self.target / "demo"]))
        self.assertFalse((self.target / "demo").exists())

    def test_removed_file_disappears_from_the_copy(self) -> None:
        extra = touch(self.source / "demo" / "references" / "old.md")
        sync("claude-code", self.root)
        self.assertTrue((self.target / "demo" / "references" / "old.md").is_file())
        extra.unlink()
        sync("claude-code", self.root)
        self.assertFalse((self.target / "demo" / "references").exists())
        self.assertTrue((self.target / "demo" / "SKILL.md").is_file())

    def test_files_of_the_user_are_never_touched(self) -> None:
        mine = touch(self.target / "mine" / "SKILL.md", b"my skill")
        sync("claude-code", self.root)
        note = touch(self.target / "demo" / "note.md", b"my note")
        shutil.rmtree(self.source / "demo")
        touch(self.source / "other" / "SKILL.md", SKILL.replace(b"name: demo", b"name: other"))
        sync("claude-code", self.root)
        self.assertEqual((mine.read_bytes(), note.read_bytes()), (b"my skill", b"my note"))
        self.assertFalse((self.target / "demo" / "SKILL.md").exists())

    def test_a_skill_of_the_user_with_the_same_name_is_not_overwritten(self) -> None:
        mine = touch(self.target / "demo" / "SKILL.md", b"my skill")
        with self.assertRaisesRegex(ValueError, "was not created by a sync"):
            sync("claude-code", self.root)
        self.assertEqual(mine.read_bytes(), b"my skill")

    def test_copies_from_an_older_version_are_adopted(self) -> None:
        touch(self.target / "demo" / "SKILL.md", SKILL)
        self.assertEqual(sync("claude-code", self.root).copied, [self.target / "demo"])

    def test_record_cannot_point_outside_the_folder(self) -> None:
        outside = touch(self.root / "important.txt")
        touch(self.target / RECORD_NAME, b'{"files": ["../../important.txt"]}')
        with self.assertRaisesRegex(ValueError, "damaged"):
            sync("claude-code", self.root)
        self.assertTrue(outside.is_file())

    def test_folder_without_a_clone_gets_the_packed_skills_for_every_agent(self) -> None:
        films = self.root / "films"
        for agent, folder in TARGETS.items():
            with self.subTest(agent=agent):
                target = films / (folder or SKILLS_DIR)
                self.assertEqual(sync(agent, films, self.source).copied, [target / "demo"])
                self.assertEqual((target / "demo" / "SKILL.md").read_bytes(), SKILL)

    def test_files_of_the_kit_get_an_address_without_a_clone(self) -> None:
        text = "See `{}docs/a.md` and `{}src/reelskit/standards.py`, keep `work/assets/` and run `reels init`.\n"
        skill = touch(self.source / "demo" / "SKILL.md", SKILL + text.replace("{}", "").encode())
        touch(self.source / "demo" / "scripts" / "a.py", b"# `docs/a.md`\n")
        films = self.root / "films"
        agent, folder = next((agent, folder) for agent, folder in TARGETS.items() if folder)
        for _ in range(2):
            sync(agent, films, self.source)
        demo = films / folder / "demo"
        self.assertEqual((demo / "SKILL.md").read_bytes(), SKILL + text.replace("{}", f"{FILES}/").encode())
        self.assertEqual((demo / "scripts" / "a.py").read_bytes(), b"# `docs/a.md`\n")
        sync(agent, self.root)
        self.assertEqual((self.target / "demo" / "SKILL.md").read_bytes(), skill.read_bytes())

    def test_unknown_agent_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            sync("unknown", self.root)


if __name__ == "__main__":
    unittest.main()
