import contextlib
import io
import json
import re
import tempfile
import unittest
from datetime import date
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.agents.skills import SKILLS_DIR
from reelskit.agents.sync import sync
from reelskit.agents.targets import TARGETS, installed
from reelskit.cli.app import main
from support import ROOT, touch

SKILL = b"---\nname: demo\ndescription: Demo skill.\n---\n"
COPIES = [name for name, target in TARGETS.items() if target.folder]


class TargetTests(unittest.TestCase):
    def test_docs_name_every_tool_with_its_folder_link_and_check_date(self) -> None:
        text = (ROOT / "docs" / "architecture" / "04-agents.md").read_text(encoding="utf-8")
        rows = re.findall(r"^\| \[(.+?)\]\((https://\S+)\) \| `([\w-]+)` \| `(\S+?)/` \| .+ \| (\S+) \|$", text, re.M)
        expected = [
            (target.title, target.docs, name, target.reads.as_posix(), target.checked)
            for name, target in TARGETS.items()
        ]
        self.assertEqual(sorted(rows), sorted(expected))
        for target in TARGETS.values():
            self.assertLessEqual(date(2026, 12, 1), date.fromisoformat(target.checked))

    def test_git_ignores_every_folder_with_copies(self) -> None:
        ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertGreaterEqual(len(COPIES), 2)
        for name in COPIES:
            self.assertIn(f"{TARGETS[name].reads.as_posix()}/", ignored)

    def test_a_tool_is_found_by_its_command_or_its_settings_folder(self) -> None:
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (home / ".gemini").mkdir()
        touch(home / ".qwen", b"a file and not a folder")
        with mock.patch("shutil.which", {"cursor-agent": "x", "claude": "y"}.get):
            found = {
                "claude-code": "command claude",
                "cursor": "command cursor-agent",
                "gemini-cli": "folder ~/.gemini",
            }
            self.assertEqual(installed(home), found)


class CommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(contextlib.chdir(self.root))
        self.source = touch(self.root / SKILLS_DIR / "demo" / "SKILL.md", SKILL)
        touch(self.root / "src" / "reelskit" / "cli.py")

    def run_with(self, found: dict[str, str], *arguments: str) -> dict[str, Any]:
        output = io.StringIO()
        with mock.patch("reelskit.cli.agents.installed", return_value=found), contextlib.redirect_stdout(output):
            self.assertEqual(main([*arguments, "--json"]), 0)
        result: dict[str, Any] = json.loads(output.getvalue())
        return result

    def texts(self, found: dict[str, str], *arguments: str) -> list[tuple[str, str]]:
        messages = self.run_with(found, *arguments)["messages"]
        return [(message["code"], message["text"]) for message in messages]

    def test_detect_syncs_every_tool_that_was_found_and_no_other(self) -> None:
        found = {"cline": "command cline", "gemini-cli": "folder ~/.gemini"}
        self.assertEqual(
            self.texts(found, "skills", "sync", "--detect"),
            [
                ("skills.found", "found cline: command cline"),
                ("skills.copied", f"copied: {self.root / '.cline' / 'skills' / 'demo'}"),
                ("skills.found", "found gemini-cli: folder ~/.gemini"),
                ("skills.not_needed", "gemini-cli reads .agents/skills directly, nothing to copy"),
            ],
        )
        self.assertEqual((self.root / ".cline" / "skills" / "demo" / "SKILL.md").read_bytes(), SKILL)
        self.assertFalse((self.root / ".claude").exists())

    def test_detect_without_a_tool_copies_nothing(self) -> None:
        self.assertEqual([code for code, _ in self.texts({}, "skills", "sync", "--detect")], ["skills.none_found"])
        self.assertFalse((self.root / ".claude").exists())

    def test_every_copy_target_keeps_the_rule_for_removed_skills(self) -> None:
        for name in COPIES:
            folder = self.root / TARGETS[name].reads
            with self.subTest(name):
                touch(self.source, SKILL)
                mine = touch(folder / "mine" / "SKILL.md", b"my skill")
                sync(name, self.root)
                self.source.unlink()
                self.assertEqual(sync(name, self.root), ([], [folder / "demo"]))
                self.assertEqual((mine.read_bytes(), (folder / "demo").exists()), (b"my skill", False))

    def test_list_shows_the_folders_and_the_copies_that_differ(self) -> None:
        self.assertEqual(self.installed_in_list(), [(".agents/skills", True)])
        sync("cline", self.root)
        sync("claude-code", self.root)
        touch(self.source, SKILL + b"new line\n")
        sync("claude-code", self.root)
        self.assertEqual(
            self.installed_in_list(), [(".agents/skills", True), (".claude/skills", True), (".cline/skills", False)]
        )
        (warning, _) = self.texts({}, "skills", "list")
        text = "copies in .cline/skills that differ from .agents/skills: 1. Run reels skills sync --agent cline"
        self.assertEqual(warning, ("skills.old_copy", text))
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
            main(["skills", "list"])
        self.assertIn(".agents/skills, .claude/skills, .cline/skills (differs)", output.getvalue())

    def installed_in_list(self) -> list[tuple[str, bool]]:
        [skill] = self.run_with({}, "skills", "list")["data"]["skills"]
        self.assertEqual(skill["name"], "demo")
        return [(place["folder"], place["up_to_date"]) for place in skill["installed"]]

    def test_new_and_removed_files_count_as_a_difference_but_own_files_do_not(self) -> None:
        extra = self.source.parent / "references" / "new.md"
        copy = self.root / ".cline" / "skills" / "demo"
        sync("cline", self.root)
        touch(copy / "notes.md", b"my notes")
        self.assertEqual(self.installed_in_list()[1:], [(".cline/skills", True)])
        touch(extra)
        self.assertEqual(self.installed_in_list()[1:], [(".cline/skills", False)])
        sync("cline", self.root)
        extra.unlink()
        self.assertEqual(self.installed_in_list()[1:], [(".cline/skills", False)])
        sync("cline", self.root)
        self.assertEqual(self.installed_in_list()[1:], [(".cline/skills", True)])
        self.assertTrue((copy / "notes.md").is_file())


if __name__ == "__main__":
    unittest.main()
