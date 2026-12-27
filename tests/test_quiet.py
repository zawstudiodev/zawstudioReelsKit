from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
from unittest import mock

from reelskit.cli import console, quiet
from test_json_output import JsonTestCase


class CommandTests(JsonTestCase):
    def test_successful_command_prints_nothing(self) -> None:
        for arguments in (["--quiet", "check", "reel"], ["check", "reel", "--qui"], ["version", "--quiet"]):
            with self.subTest(arguments):
                self.assertEqual(self.run_text(*arguments), (0, "", ""))

    def test_failure_stays_on_standard_error(self) -> None:
        self.assertEqual(
            self.run_text("check", "none", "--quiet"),
            (1, "", f"[FAIL] missing file: {Path('none/data/reel.json')}\n"),
        )

    def test_json_output_does_not_change(self) -> None:
        self.assertEqual(self.run_text("check", "reel", "--json", "--quiet"), self.run_text("check", "reel", "--json"))
        self.assertTrue(json.loads(self.run_text("version", "--quiet", "--json")[1])["ok"])


class FilterTests(JsonTestCase):
    def run_quiet(self, text: str) -> str:
        def command() -> int:
            print(text, end="")
            return 0

        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            quiet.run(command)
        return errors.getvalue()

    def test_marked_lines_keep_their_indented_lines(self) -> None:
        printed = "[OK] a\n       Fix: no\n[FAIL] b\n       Fix: yes\nNote: c\n[WARN] d\n\ne\n[FAIL] f"
        self.assertEqual(self.run_quiet(printed), "[FAIL] b\n       Fix: yes\n[WARN] d\n[FAIL] f\n")

    def test_failed_check_and_question(self) -> None:
        def command() -> int:
            console.row(False, "title", "too wide")
            console.row(True, "title", "fits")
            with console.progress(), mock.patch("builtins.input") as asked, self.assertRaisesRegex(ValueError, "--yes"):
                console.confirmed("Delete?", "nothing was deleted")
            asked.assert_not_called()
            return 1

        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            self.assertEqual(quiet.run(command), 1)
        self.assertEqual(errors.getvalue(), "[FAIL] title: too wide\n")
        self.assertFalse(quiet.active())
