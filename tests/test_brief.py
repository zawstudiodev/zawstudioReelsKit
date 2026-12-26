import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

import reelskit
from reelskit.cli.app import main
from reelskit.project import brief
from reelskit.project.config import check_project
from reelskit.schema import SpecError
from support import touch

PROJECT = Path("work/projects/reel")
ANSWERS = {
    "goal": "leads",
    "viewer": "people who say \"I have no time\" and 'later'",
    "message": "-20 % for {all} rooms \\ żółć ☕ 👩‍🚀",
    "length": "20",
    "platform": "tiktok",
    "next": "book a visit",
}
EMPTY_BRIEF = """# Brief: reel

- Goal (reach / leads / portfolio):
- Viewer:
- Main idea in one sentence:
- Length (seconds):
- Platform:
- What the viewer should do next:
- Tone:
- Footage and materials you already have:
"""


class Terminal(io.StringIO):
    """Stands in for a terminal where a person types ``lines``."""

    def __init__(self, *lines: str) -> None:
        super().__init__("".join(f"{line}\n" for line in lines))

    def isatty(self) -> bool:
        return True


class AnswerTests(unittest.TestCase):
    def test_answer_becomes_one_line(self) -> None:
        for text, line in (
            ("  leads \n and\r\n\treach ", "leads and reach"),
            ("a\x00b\x1b[31m", "ab[31m"),
            ("half \ud83d here", "half here"),
            (ANSWERS["message"], ANSWERS["message"]),
            (" \n ", ""),
        ):
            with self.subTest(text):
                self.assertEqual(brief.checked("goal", text), line)

    def test_length_is_a_number_of_seconds(self) -> None:
        for text, length in (("30", "30"), ("30 s", "30"), ("7,5sec", "7.5"), ("12.50 Seconds", "12.5"), ("", "")):
            with self.subTest(text):
                self.assertEqual(brief.checked("length", text), length)
        for text in ("2", "181", "1:30", "ten", "-30", "nan", "30 minutes"):
            with self.subTest(text), self.assertRaisesRegex(ValueError, "^film length must be a number from 3 to 180"):
                brief.checked("length", text)

    def test_platform_is_one_of_the_choices(self) -> None:
        self.assertEqual(brief.checked("platform", " TikTok "), "tiktok")
        with self.assertRaisesRegex(ValueError, "^unknown platform 'cinema'. Available: all, instagram"):
            brief.checked("platform", "cinema")

    def test_every_wrong_answer_is_named(self) -> None:
        with self.assertRaises(SpecError) as caught:
            brief.check({"length": "long", "goal": "reach", "platform": "cinema"}, "answers.json: ")
        self.assertEqual(
            [text.partition(" must")[0][:30] for text in caught.exception.problems],
            ["answers.json: film length", "answers.json: unknown platform"],
        )

    def test_every_question_has_an_example(self) -> None:
        self.assertEqual([question.name for question in brief.QUESTIONS], list(ANSWERS))
        for question in brief.QUESTIONS:
            with self.subTest(question.name):
                self.assertTrue(question.text.endswith("?"))
                self.assertTrue(question.example)

    def test_brief_keeps_an_empty_line_for_an_open_question(self) -> None:
        self.assertEqual(brief.document("reel"), EMPTY_BRIEF)
        self.assertIn(
            "\n- Viewer: owners\n- Main idea in one sentence:\n", brief.document("reel", {"viewer": "owners"})
        )


class InitTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.errors = self.enterContext(contextlib.redirect_stderr(io.StringIO()))

    def init(self, *options: str, typed: tuple[str, ...] | None = None, code: int = 0) -> str:
        """Create the project, in a terminal when somebody types, and return the output."""
        output = io.StringIO() if typed is None else Terminal()
        stdin = io.StringIO("never read\n" * 9) if typed is None else Terminal(*typed)
        with contextlib.redirect_stdout(output), mock.patch("sys.stdin", stdin):
            self.assertEqual(main(["init", "reel", *options]), code, self.errors.getvalue())
        return output.getvalue()

    def reel(self) -> dict[str, Any]:
        self.assertEqual(check_project(PROJECT), [])
        found: dict[str, Any] = json.loads((PROJECT / "data" / "reel.json").read_text("utf-8"))
        return found

    def assert_every_answer(self) -> None:
        lines = (PROJECT / "brief.md").read_text("utf-8").splitlines()
        self.assertEqual([line.partition(": ")[2] for line in lines[2:8]], list(ANSWERS.values()))
        reel = self.reel()
        self.assertEqual((reel["duration_s"], reel["platform"]), (20, "tiktok"))
        self.assertEqual(reel["brief"], {name: ANSWERS[name] for name in ("goal", "viewer", "message", "next")})

    def test_typed_answers_fill_the_brief(self) -> None:
        output = self.init("--ask", typed=tuple(ANSWERS.values()))
        self.assert_every_answer()
        for number, question in enumerate(brief.QUESTIONS, 1):
            self.assertIn(f"{number}/6 {question.text}\n    Example: {question.example}\n", output)
        self.assertIn("complete brief.md and change the animation in film/, also its length from 4 s to 20 s", output)

    def test_every_question_can_be_left_out(self) -> None:
        output = self.init("--ask", typed=("",) * 6)
        self.assertEqual((PROJECT / "brief.md").read_text("utf-8"), EMPTY_BRIEF)
        self.assertNotIn("brief", self.reel())
        self.assertIn("fill in brief.md and change the animation in film/\n", output)

    def test_wrong_answer_is_asked_again(self) -> None:
        output = self.init("--ask", typed=("", "", "", "ten", "1:30", "4 s", "cinema", "YouTube", ""))
        self.assertEqual(output.count("film length must be a number from 3 to 180 seconds"), 2)
        self.assertEqual(output.count("unknown platform 'cinema'"), 1)
        self.assertEqual((self.reel()["duration_s"], self.reel()["platform"]), (4, "youtube"))
        self.assertIn("complete brief.md and change the animation in film/\n", output)

    def test_only_open_questions_are_asked(self) -> None:
        touch(Path("answers.json"), json.dumps({"goal": "leads", "viewer": ANSWERS["viewer"], "length": 20}).encode())
        options = ("--brief", "answers.json", "--platform", "tiktok", "--message", ANSWERS["message"])
        output = self.init("--ask", *options, typed=(ANSWERS["next"],))
        self.assert_every_answer()
        self.assertIn("1/1 What should the viewer do next?", output)
        self.assertNotIn(brief.QUESTIONS[0].text, output)

    def test_agent_gives_options_and_is_not_asked(self) -> None:
        self.init(*(f"--{name}={answer}" for name, answer in ANSWERS.items()), "--ask")
        self.assert_every_answer()

    def test_agent_gives_a_file(self) -> None:
        touch(Path("answers.json"), json.dumps(ANSWERS | {"length": 20.0, "goal": "reach"}).encode("utf-8-sig"))
        self.init("--brief", "answers.json", "--goal", "leads")
        self.assert_every_answer()

    def test_wrong_file_creates_nothing(self) -> None:
        for content, problem in (
            ('{"lenght": 20}', "answers.json: unknown field lenght, did you mean length?"),
            ('{"goal": 5}', "answers.json: goal must be text"),
            ('{"length": true}', "answers.json: film length must be a number from 3 to 180 seconds"),
            ('{"goal": "say "yes""}', "answers.json: invalid JSON"),
        ):
            with self.subTest(content):
                touch(Path("answers.json"), content.encode())
                self.init("--brief", "answers.json", code=2)
                self.assertIn(f"[FAIL] {problem}", self.errors.getvalue())
        self.init("--brief", "none.json", code=2)
        self.assertIn("[FAIL] no such file: none.json", self.errors.getvalue())
        self.assertFalse(PROJECT.exists())

    def test_nothing_is_asked_without_a_terminal(self) -> None:
        self.assertEqual(self.init("--ask", code=2), "")
        self.assertIn("nobody can answer the questions here", self.errors.getvalue())
        report = json.loads(self.init("--ask", "--json", typed=("leads",) * 6, code=2))
        self.assertEqual([message["code"] for message in report["messages"]], ["project.no_answers"])
        self.assertFalse(Path("work").exists())

    def test_piped_input_is_not_an_answer(self) -> None:
        command = (sys.executable, "-m", "reelskit", "init", "reel", "--ask")
        with mock.patch.dict("os.environ", {"PYTHONPATH": str(Path(reelskit.__file__).parents[1])}):
            result = subprocess.run(command, input=b"leads\n" * 6, capture_output=True, check=False, timeout=60)
        self.assertEqual((result.returncode, result.stdout), (2, b""))
        self.assertFalse(Path("work").exists())

    def test_end_of_input_creates_nothing(self) -> None:
        self.init("--ask", typed=("leads", "owners"), code=2)
        self.assertIn("no project was created", self.errors.getvalue())
        self.assertFalse(PROJECT.exists())

    def test_name_is_checked_before_the_first_question(self) -> None:
        self.init()
        self.assertEqual(self.init("--ask", typed=(), code=2), "")
        self.assertIn("project already exists", self.errors.getvalue())


if __name__ == "__main__":
    unittest.main()
