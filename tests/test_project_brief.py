import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from reelskit.cli.app import main
from reelskit.project import brief
from reelskit.schema import SpecError
from support import ROOT


class BriefTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def init(self, *options: str) -> tuple[dict[str, object], str]:
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["init", "spring", "--projects-root", str(self.root), *options]), 0)
        project = self.root / "spring"
        config = json.loads((project / "data" / "reel.json").read_text(encoding="utf-8"))
        return config, (project / "brief.md").read_text(encoding="utf-8")

    def test_length_takes_seconds_in_several_forms(self) -> None:
        self.assertEqual([brief.seconds(text) for text in ("30", "15 s", "12,5s")], [30, 15, 12.5])
        for wrong in ("soon", "1", "600", "nan"):
            with self.subTest(wrong), self.assertRaises(ValueError):
                brief.seconds(wrong)

    def test_options_write_the_brief_and_the_settings_without_questions(self) -> None:
        said = 'say "yes" to {us}, C:\\dates\nnow'
        config, text = self.init("--message", said, "--length", "30", "--platform", "tiktok")
        self.assertEqual((config["target_seconds"], config["platform"]), (30, "tiktok"))
        self.assertIn('- Main message: say "yes" to {us}, C:\\dates now\n', text)
        self.assertIn("- Goal:\n", text)

    def test_answers_from_a_file_and_an_option_wins(self) -> None:
        answers = self.root / "answers.json"
        answers.write_text(json.dumps({"goal": 'a "quoted" goal', "length": 15}), encoding="utf-8-sig")
        config, text = self.init("--answers", str(answers), "--length", "20")
        self.assertEqual(config["target_seconds"], 20)
        self.assertIn('- Goal: a "quoted" goal\n', text)

    def test_unknown_answers_are_refused(self) -> None:
        answers = self.root / "answers.json"
        answers.write_text('{"aim": "x"}', encoding="utf-8")
        with self.assertRaises(SpecError):
            brief.load_answers(answers)

    def test_no_questions_without_a_terminal(self) -> None:
        with patch("sys.stdin.isatty", return_value=False), patch("builtins.input") as asked:
            config, _ = self.init("--ask")
        asked.assert_not_called()
        self.assertNotIn("target_seconds", config)

    def test_no_questions_when_input_is_the_empty_device(self) -> None:
        command = [sys.executable, "-m", "reelskit", "init", "spring", "--projects-root", str(self.root), "--ask"]
        environment = os.environ | {"PYTHONPATH": str(ROOT / "src"), "PYTHONUTF8": "1"}
        done = subprocess.run(
            command, stdin=subprocess.DEVNULL, env=environment, capture_output=True, encoding="utf-8", check=False
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("No questions were asked without a terminal", done.stdout)
        self.assertNotIn(brief.QUESTIONS[0].question, done.stdout)

    def test_a_wrong_answer_is_asked_again(self) -> None:
        typed = ["more views", "", "", "long", "45", "Instagram", "follow"]
        with patch("reelskit.cli.console.typed_input", return_value=True), patch("builtins.input", side_effect=typed):
            config, text = self.init("--ask")
        self.assertEqual((config["target_seconds"], config["platform"]), (45, "instagram"))
        self.assertIn("- Next action: follow\n", text)

    def test_wrong_option_creates_no_project(self) -> None:
        with redirect_stdout(io.StringIO()), patch("sys.stderr", io.StringIO()):
            code = main(["init", "spring", "--projects-root", str(self.root), "--length", "long"])
        self.assertEqual(code, 2)
        self.assertFalse((self.root / "spring").exists())


if __name__ == "__main__":
    unittest.main()
