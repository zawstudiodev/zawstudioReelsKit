import contextlib
import io
import json
import sys
import tempfile
import unittest
import unittest.mock as mock
from pathlib import Path

from reelskit.agents import evals
from reelskit.agents.skills import discover
from reelskit.standards import EVAL_CHARS_PER_TOKEN, EVAL_RUNS, EVAL_TIMEOUT_S
from support import ROOT, touch

sys.path.insert(0, str(ROOT / "scripts"))

import eval_skills

AGENT = """import pathlib
skill = pathlib.Path(".agents/skills/demo/SKILL.md")
text = skill.read_text(encoding="utf-8") if skill.is_file() else ""
print("asked for the audience" if "Ask for the audience." in text else "99% of people love it")
"""


class EvalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        task = {
            "prompt": "Write a line.",
            "facts": [{"kind": "contains", "text": "audience"}, {"kind": "no_new_numbers"}],
        }
        touch(self.root / "evals" / "demo" / "one" / "task.json", json.dumps(task).encode())
        touch(self.root / "agent.py", AGENT.encode())
        self.command = [sys.executable, str(self.root / "agent.py")]

    def skill(self, text: str) -> None:
        touch(self.root / ".agents" / "skills" / "demo" / "SKILL.md", text.encode())

    def rate(self, with_skill: bool) -> float:
        task = evals.load(self.root)[0]
        return evals.pass_rate(self.root, task, self.command, with_skill, runs=2).share

    def test_a_broken_skill_gets_a_lower_result(self) -> None:
        self.skill("Ask for the audience.")
        good = self.rate(True)
        self.assertEqual((good, self.rate(False)), (1.0, 0.0))
        self.skill("Write something.")
        self.assertLess(self.rate(True), good)

    def test_numbers_of_lists_are_no_facts(self) -> None:
        task = evals.load(self.root)[0]
        touch(self.root / "run" / "answer.md", b"1. audience\n| 2 | x |\n")
        self.assertEqual(evals.failed_facts(task, self.root / "run"), [])

    def test_a_missing_file_fails_a_fact(self) -> None:
        task = evals.load(self.root)[0]
        self.assertEqual(len(evals.failed_facts(task, self.root)), 2)

    def test_the_cost_is_shown_before_the_start(self) -> None:
        self.skill("x")
        text = evals.plan(self.root, evals.load(self.root), 3, 0.5)
        self.assertIn("Calls of the agent command: 6", text)
        self.assertIn("about 3.00", text)
        self.assertIn("not known", evals.plan(self.root, evals.load(self.root), 3, None))

    def script(self, *arguments: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = eval_skills.main(list(arguments))
        return code, out.getvalue()

    def test_no_run_starts_without_a_shown_cost(self) -> None:
        with mock.patch.object(evals, "pass_rate") as run:
            code, text = self.script("--agent", "agent", "--yes")
            self.assertEqual(code, 2)
            self.assertIn("--cost-per-run", text)
            for cost in ("-1", "nan", "inf"):
                self.assertEqual(self.script("--agent", "agent", "--yes", "--cost-per-run", cost)[0], 2)
        run.assert_not_called()

    def test_the_total_is_printed_before_the_question(self) -> None:
        with mock.patch("builtins.input", return_value="n") as asked:
            code, text = self.script("reel-brief", "--agent", "agent", "--cost-per-run", "0.5")
        asked.assert_called_once()
        self.assertEqual(code, 0)
        self.assertLess(text.index("Cost: about 9.00"), text.index("Nothing was run."))

    def test_limits_of_a_run(self) -> None:
        self.assertEqual((EVAL_RUNS, EVAL_TIMEOUT_S, EVAL_CHARS_PER_TOKEN), (3, 900, 4))

    def test_five_skills_have_three_tasks_each(self) -> None:
        tasks = evals.load(ROOT)
        counts = {skill: sum(task.skill == skill for task in tasks) for skill in {task.skill for task in tasks}}
        self.assertGreaterEqual(sum(count >= 3 for count in counts.values()), 5)
        self.assertLessEqual(set(counts), {skill.name for skill in discover(ROOT)[0]})


if __name__ == "__main__":
    unittest.main()
