import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelskit.cli.app import main
from support import touch

PAGE = "work/projects/demo/film/index.html"
PROJECT = "work/projects/demo"


class LintTests(unittest.TestCase):
    def setUp(self) -> None:
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(contextlib.chdir(root))
        self.run_command("init", "demo")

    def run_command(self, *arguments: str) -> tuple[int, str]:
        with contextlib.redirect_stdout(io.StringIO()) as output, contextlib.redirect_stderr(output):
            code = main(list(arguments))
        return code, output.getvalue()

    def page(self, code: str) -> None:
        touch(Path(PAGE), f"<script>\n{code}\n</script>".encode())

    def test_new_project_passes(self) -> None:
        self.assertEqual(self.run_command("lint", PROJECT), (0, "[OK] no code that gives unstable frames in 3 files\n"))
        self.assertNotIn("[WARN]", self.run_command("check", PROJECT)[1])

    def test_findings_fail_the_command_and_warn_in_a_check(self) -> None:
        self.page("Math.random();\nsetTimeout(show, 5);")
        lines = [
            f"{PAGE}:2: Math.random does not belong to a moment of the film, use random(seed) from motion.js",
            f"{PAGE}:3: setTimeout waits in real time, compare the time t of update(t) with a second of the film",
        ]
        self.assertEqual(self.run_command("lint", PROJECT), (1, "".join(f"[FAIL] {line}\n" for line in lines)))
        code, output = self.run_command("check", PROJECT)
        self.assertEqual(code, 0)
        self.assertEqual(
            [line for line in output.splitlines() if "[WARN]" in line], [f"[WARN] {line}" for line in lines]
        )

    def test_json_has_every_finding(self) -> None:
        self.page("Date.now();\nimport './vendor/three.js';")
        touch(Path(PAGE).with_name("vendor") / "three.js")
        code, output = self.run_command("lint", PROJECT, "--json")
        report = json.loads(output)
        self.assertEqual((code, report["ok"]), (1, False))
        self.assertEqual([message["code"] for message in report["messages"]], ["page.libraries", "page.unstable"])
        finding = report["data"]["findings"][0]
        self.assertEqual((finding["file"], finding["line"], finding["rule"]), (PAGE, 2, "clock"))
        self.assertEqual(report["data"]["files"], [PAGE])

    def test_text_film_has_no_page(self) -> None:
        Path(PROJECT, "data/motion.json").rename(Path(PROJECT, "data/film.json"))
        code, output = self.run_command("lint", PROJECT)
        self.assertEqual(code, 0)
        self.assertIn("there is no page code to check", output)

    def test_missing_page_is_named(self) -> None:
        Path(PAGE).unlink()
        self.assertEqual(self.run_command("lint", PROJECT), (2, f"[FAIL] motion.json: missing file {PAGE}\n"))

    def test_render_warns_once(self) -> None:
        self.page("Date.now(); Math.random();")
        with mock.patch("reelskit.motion.render.render", side_effect=RuntimeError("no browser")):
            output = self.run_command("render", PROJECT)[1]
        self.assertEqual(output.count("[WARN]"), 1, output)
        self.assertIn(f"on the internet in 2 places, run `reels lint {PROJECT}`", output)
