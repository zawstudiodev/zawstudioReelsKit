from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

from reelskit.integrations import mcp
from support import ROOT


def request(method: str, params: dict[str, Any] | None = None, number: int = 1) -> bytes:
    return json.dumps({"jsonrpc": "2.0", "id": number, "method": method, "params": params or {}}).encode()


def call(name: str, arguments: dict[str, Any], run: mcp.Run) -> dict[str, Any]:
    reply = mcp.handle(request("tools/call", {"name": name, "arguments": arguments}), run)
    assert reply is not None
    return dict(reply["result"])


class McpTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(folder.name)
        Path("work/projects/demo").mkdir(parents=True)
        Path("secret.srt").write_text("private", encoding="utf-8")
        self.ran: list[list[str]] = []

    def run_command(self, arguments: list[str]) -> tuple[int, str]:
        self.ran.append(arguments)
        return 0, '{"ok": true, "files": []}'

    def test_a_project_is_checked_by_name(self) -> None:
        result = call("check_project", {"project": "demo"}, self.run_command)
        self.assertFalse(result["isError"])
        self.assertEqual(self.ran, [["check", str(Path("work/projects/demo").resolve())]])

    def test_paths_outside_work_are_refused(self) -> None:
        outside = ["secret.srt", "work/../secret.srt", str(Path("secret.srt").resolve())]
        for path in outside:
            for name, key in (("read_captions", "file"), ("loudness", "file"), ("check_project", "project")):
                with self.subTest(path=path, tool=name):
                    result = call(name, {key: path if "/" in path or "\\" in path else f"./{path}"}, self.run_command)
                    self.assertTrue(result["isError"])
                    self.assertIn("only paths in work/", result["content"][0]["text"])
        self.assertEqual(self.ran, [])

    def test_tools_that_write_are_marked(self) -> None:
        reply = mcp.handle(request("tools/list"))
        assert reply is not None
        writing = [tool["name"] for tool in reply["result"]["tools"] if not tool["annotations"]["readOnlyHint"]]
        self.assertEqual(writing, ["check_project", "review_frames"])

    def test_the_sheet_comes_back_as_a_picture(self) -> None:
        sheet = Path("work/projects/demo/frames.png")
        sheet.write_bytes(b"not really a picture")
        out = json.dumps({"ok": True, "files": [str(sheet)]})
        result = call("review_frames", {"project": "demo", "seconds": [1]}, lambda arguments: (0, out))
        self.assertEqual(result["content"][1]["type"], "image")

    def test_notifications_get_no_answer_and_bad_lines_an_error(self) -> None:
        self.assertIsNone(mcp.handle(b'{"jsonrpc": "2.0", "method": "notifications/initialized"}'))
        output = io.BytesIO()
        mcp.serve(io.BytesIO(b"nonsense\n\n" + request("unknown") + b"\n"), output)
        codes = [json.loads(line)["error"]["code"] for line in output.getvalue().splitlines()]
        self.assertEqual(codes, [-32700, -32601])


class ProcessTest(unittest.TestCase):
    def test_the_command_answers_over_standard_input_and_output(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            lines = request("initialize", {"protocolVersion": "2025-06-18"}) + b"\n"
            lines += request("tools/call", {"name": "list_projects", "arguments": {}}, 2) + b"\n"
            done = subprocess.run(
                [sys.executable, "-m", "reelskit", "mcp", "--folder", folder],
                input=lines,
                capture_output=True,
                env=os.environ | {"PYTHONPATH": str(ROOT / "src")},
                check=True,
                timeout=120,
            )
        first, second = map(json.loads, done.stdout.splitlines())
        self.assertEqual(first["result"]["protocolVersion"], "2025-06-18")
        self.assertIn('"ok"', second["result"]["content"][0]["text"])
