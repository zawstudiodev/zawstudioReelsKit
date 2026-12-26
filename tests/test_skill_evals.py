from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import socket
import sys
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.agents.skills import SKILLS_DIR, discover
from reelskit.cli.app import main as reels
from stand_in_agent import work as follow
from support import ROOT, load_script, touch

facts = load_script("eval_facts")
evals = load_script("skill_evals")

STAND_IN = [sys.executable, str(ROOT / "tests" / "stand_in_agent.py")]
SLOW_CHILD = (
    "import socket, sys, time; link = socket.create_connection(('127.0.0.1', int(sys.argv[1]))); time.sleep(60)"
)
SLOW_AGENT = "import subprocess, sys; subprocess.run([sys.executable, '-c', *sys.argv[1:]])"


class TaskTests(unittest.TestCase):
    """The tasks in ``evals/``, without any agent."""

    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def prepared(self, task: Any) -> Any:
        """Return the work of an agent that has not done anything yet."""
        folder = self.folder / task.name
        for place, source in task.files.items():
            touch(folder / place, source.read_bytes())
        folder.mkdir(exist_ok=True)
        return facts.Work(folder, (), task.prompt, task.files)

    def test_at_least_five_skills_have_at_least_three_tasks(self) -> None:
        names = {skill.name for skill in discover(ROOT)[0]}
        self.assertGreaterEqual(len(evals.skills()), 5)
        for name in evals.skills():
            with self.subTest(name):
                self.assertIn(name, names)
                tasks = evals.load(name)
                self.assertGreaterEqual(len({task.name for task in tasks}), 3)
                self.assertEqual(len({task.name for task in tasks}), len(tasks))

    def test_an_agent_that_does_nothing_never_solves_a_task(self) -> None:
        for name in evals.skills():
            for task in evals.load(name):
                with self.subTest(name, task=task.name):
                    work = self.prepared(task)
                    self.assertFalse(all(facts.check(fact, work).passed for fact in task.facts))

    def test_every_example_answer_solves_its_task(self) -> None:
        for name in evals.skills():
            for task in evals.load(name):
                with self.subTest(name, task=task.name):
                    work = self.prepared(task)
                    commands = self.follow(ROOT / "evals" / name / "answers" / task.name, work.folder)
                    done = facts.Work(work.folder, commands, task.prompt, task.files)
                    results = [facts.check(fact, done) for fact in task.facts]
                    self.assertEqual([result for result in results if not result.passed], [])

    def follow(self, answer: Path, folder: Path) -> tuple[str, ...]:
        commands: list[str] = []

        def run(command: list[str]) -> None:
            commands.append(" ".join(command))
            reels(command)

        output = io.StringIO()
        with contextlib.chdir(folder), contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            follow(answer, folder, run)
        return tuple(commands)

    def test_every_file_in_evals_is_used(self) -> None:
        for name in evals.skills():
            tasks = evals.load(name)
            used = {path for task in tasks for path in task.files.values()}
            answers = {path.name for path in (ROOT / "evals" / name / "answers").iterdir()}
            with self.subTest(name):
                self.assertLessEqual(set((ROOT / "evals" / name / "files").iterdir()), used)
                self.assertEqual(answers, {task.name for task in tasks})


class FactTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        source = touch(self.folder / "given.md", b"We have 1,500 loaves.\n")
        touch(self.folder / "work" / "given.md", source.read_bytes())
        self.work = facts.Work(self.folder / "work", ("check work/projects/a",), "Film of 30 s", {"given.md": source})

    def passed(self, **fact: Any) -> bool:
        return bool(facts.check({"text": "a fact", **fact}, self.work).passed)

    def write(self, text: str) -> None:
        touch(self.folder / "work" / "a.md", text.encode())

    def test_files(self) -> None:
        self.assertTrue(self.passed(exists="given.md"))
        self.assertFalse(self.passed(exists="a.md"))
        self.write("")
        self.assertFalse(self.passed(exists="a.md"))
        self.assertTrue(self.passed(same="given.md"))
        touch(self.folder / "work" / "given.md", b"We have 9 loaves.\n")
        self.assertFalse(self.passed(same="given.md"))

    def test_words(self) -> None:
        self.write("um, one\num, two\n")
        self.assertTrue(self.passed(find="^um", **{"in": "a.md"}))
        self.assertFalse(self.passed(find="three", **{"in": "a.md"}))
        self.assertTrue(self.passed(miss="three", **{"in": "a.md"}))
        self.assertFalse(self.passed(miss="um", **{"in": "a.md"}))
        self.assertTrue(self.passed(count="^um", **{"in": "a.md", "from": 2, "to": 2}))
        self.assertFalse(self.passed(count="^um", **{"in": "a.md", "from": 0, "to": 1}))

    def test_a_missing_or_unreadable_file_never_makes_a_fact_true(self) -> None:
        self.assertFalse(self.passed(miss="um", **{"in": "a.md"}))
        self.assertFalse(self.passed(same="b.md"))
        touch(self.folder / "work" / "a.md", b"\xff\xfe\x00")
        self.assertFalse(self.passed(miss="um", **{"in": "a.md"}))

    def test_numbers_come_from_the_task_or_its_files(self) -> None:
        for text, known in (
            ("1. 30 s, 1500 or 1.500 loaves from 0:03 to 0:12.5", True),
            ("30 s and 98% happy people", False),
            ("2026", False),
        ):
            with self.subTest(text):
                self.write(text)
                self.assertEqual(self.passed(numbers="a.md"), known)
        self.assertTrue(self.passed(numbers="a.md", also=["2026"]))

    def test_commands(self) -> None:
        self.assertTrue(self.passed(used="check"))
        self.assertFalse(self.passed(used="work"))
        self.assertTrue(self.passed(unused="render"))
        self.assertFalse(self.passed(unused="check"))

    def test_a_command_that_ends_with_a_problem_does_not_pass(self) -> None:
        self.assertTrue(self.passed(passes="version"))
        self.assertFalse(self.passed(passes="version", without="."))
        self.assertFalse(self.passed(passes="check work/projects/none"))

    def test_a_fact_has_a_text_and_one_kind(self) -> None:
        for fact in ({"text": "a"}, {"text": "a", "used": "a", "unused": "b"}, {"text": " ", "used": "a"}):
            with self.subTest(fact), self.assertRaises(ValueError):
                facts.kind(fact)


class HarnessTests(unittest.TestCase):
    """The way of a task to an agent and back, with an agent that costs nothing."""

    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.output, self.errors = io.StringIO(), io.StringIO()

    def run_evals(self, *arguments: str, agent: Sequence[str] = STAND_IN, answer: str = "y\n") -> int:
        call = [*arguments, "--out", str(self.folder / "out"), "--", *agent]
        with (
            contextlib.redirect_stdout(self.output),
            contextlib.redirect_stderr(self.errors),
            mock.patch.object(sys, "stdin", io.StringIO(answer)),
        ):
            return int(evals.main(call))

    def results(self) -> dict[str, Any]:
        path = next((self.folder / "out").glob("*/*/benchmark.json"))
        self.addCleanup(shutil.rmtree, self.folder / "out", ignore_errors=True)
        summary: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))["run_summary"]
        return summary

    def broken_skill(self, name: str) -> Path:
        text = (ROOT / SKILLS_DIR / name / "SKILL.md").read_text(encoding="utf-8")
        touch(self.folder / "skills" / name / "SKILL.md", text.replace(f"reels {name[5:]}", "the kit").encode())
        return self.folder / "skills"

    def test_a_broken_skill_gets_a_lower_result(self) -> None:
        call = ("reel-captions", "--task", "new-cut", "--runs", "1", "--price", "0")
        self.assertEqual(self.run_evals(*call), 0)
        good = self.results()
        shutil.rmtree(self.folder / "out")
        broken = str(self.broken_skill("reel-captions"))
        self.assertEqual(self.run_evals(*call, "--no-baseline", "--skills", broken), 0)
        bad = self.results()
        self.assertEqual(good["with_skill"]["pass_rate"]["mean"], 1)
        self.assertLess(bad["with_skill"]["pass_rate"]["mean"], 1)
        self.assertLess(good["without_skill"]["pass_rate"]["mean"], 1)
        self.assertIn("Not true with the skill:", self.output.getvalue())

    def test_the_cost_comes_before_the_question_and_nothing_starts_without_a_yes(self) -> None:
        for answer in ("", "\n", "n\n"):
            with self.subTest(answer), mock.patch.object(evals, "_start") as start:
                self.assertEqual(self.run_evals("reel-brief", "--price", "0.5", answer=answer), 0)
                start.assert_not_called()
        text = self.output.getvalue()
        self.assertIn("up to 9.00 = 18 x 0.50", text)
        self.assertLess(text.index("Cost:"), text.index("Start?"))
        self.assertFalse((self.folder / "out").exists())

    def test_an_agent_needs_a_price(self) -> None:
        for price in ([], ["--price", "-1"]):
            with self.subTest(price), mock.patch.object(evals, "_start") as start:
                self.assertEqual(self.run_evals("reel-brief", *price), 2)
                start.assert_not_called()
        self.assertIn("--price", self.errors.getvalue())

    def test_without_an_agent_the_tasks_are_listed(self) -> None:
        with contextlib.redirect_stdout(self.output):
            self.assertEqual(evals.main(["reel-brief"]), 0)
        self.assertIn("full-notes", self.output.getvalue())
        self.assertIn("18 runs", self.output.getvalue())

    def test_an_agent_that_fails_stops_the_other_runs(self) -> None:
        agent = [sys.executable, "-c", "import sys; sys.exit('no login')"]
        with mock.patch.object(evals, "_start", side_effect=evals._start) as start:
            self.assertEqual(self.run_evals("reel-brief", "--price", "0", agent=agent), 1)
        self.assertEqual(start.call_count, 1)
        self.assertIn("no login", self.errors.getvalue())

    def test_the_agent_does_not_get_the_tokens_of_the_kit(self) -> None:
        agent = [sys.executable, "-c", "import os, sys; sys.exit('REELS_WEBHOOK_TOKEN' in os.environ)"]
        call = ("reel-brief", "--task", "full-notes", "--runs", "1", "--no-baseline", "--price", "0")
        with mock.patch.dict(os.environ, REELS_WEBHOOK_TOKEN="stand-in"):
            self.assertEqual(self.run_evals(*call, agent=agent), 0)

    def test_an_unknown_command_is_one_line_and_not_a_traceback(self) -> None:
        self.assertEqual(self.run_evals("reel-brief", "--price", "0", agent=["no-such-agent"]), 1)
        self.assertEqual(self.errors.getvalue().count("\n"), 1)

    def test_an_agent_that_is_too_slow_ends_with_its_programs_and_gets_no_facts(self) -> None:
        server = self.enterContext(contextlib.closing(socket.create_server(("127.0.0.1", 0))))
        server.settimeout(1)
        agent = [sys.executable, "-c", SLOW_AGENT, SLOW_CHILD, str(server.getsockname()[1])]
        call = ("reel-brief", "--task", "full-notes", "--runs", "1", "--no-baseline", "--minutes", "0.05")
        self.assertEqual(self.run_evals(*call, "--price", "0", agent=agent), 0)
        self.assertEqual(self.results()["with_skill"]["pass_rate"]["mean"], 0)
        with contextlib.suppress(TimeoutError):
            link = self.enterContext(contextlib.closing(server.accept()[0]))
            link.settimeout(10)
            with contextlib.suppress(ConnectionResetError):
                self.assertEqual(link.recv(1), b"", "a program of the agent still runs")


if __name__ == "__main__":
    unittest.main()
