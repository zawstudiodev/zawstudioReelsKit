from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from reelskit.cli.app import main
from reelskit.motion import code_tokens
from reelskit.standards import MAX_CODE_LINE_CHARS, MIN_VIEW_TEXT_SIZE

OLD = 'def greet(name):\n    print("Hi", name)\n'
NEW = 'def greet(name, mark="!"):\n    # say it\n    print("Hi", name + mark)\n'


class CodeBlockTest(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.folder / "old.py").write_text(OLD, encoding="utf-8")
        (self.folder / "new.py").write_text(NEW, encoding="utf-8")

    def run_code(self, *options: str) -> tuple[int, str]:
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = main(["code", str(self.folder / "new.py"), "--out", str(self.folder / "code.json"), *options])
        return code, output.getvalue()

    def test_a_change_keeps_the_numbers_of_the_tokens_that_stay(self) -> None:
        self.assertEqual(self.run_code("--before", str(self.folder / "old.py"))[0], 0)
        old, new = json.loads((self.folder / "code.json").read_text(encoding="utf-8"))["versions"]
        before = {token[0]: token[3] for token in old["tokens"]}
        kept = [token[3] for token in new["tokens"] if token[0] in before]
        self.assertEqual(kept, [token[3] for token in old["tokens"]])
        self.assertIn([2, 4, "print", "call"], [token[1:] for token in new["tokens"]])
        self.assertEqual({token[4] for token in new["tokens"] if token[3] == "def"}, {"keyword"})
        self.assertEqual(new["lines"], 3)

    def test_chosen_lines_lose_their_shared_indent_and_keep_their_colors(self) -> None:
        tokens = code_tokens.read_tokens(self.folder / "new.py", (2, 3), "python")
        self.assertEqual(tokens[0], [0, 0, "# say it", "comment"])
        with self.assertRaisesRegex(ValueError, "has 3 lines"):
            code_tokens.read_tokens(self.folder / "new.py", (3, 4), "python")
        with self.assertRaisesRegex(ValueError, "--lines"):
            code_tokens.parse_lines("4-2")

    def test_a_long_line_is_warned_about_and_the_text_stays_readable(self) -> None:
        (self.folder / "new.py").write_text("x = " + "1" * MAX_CODE_LINE_CHARS, encoding="utf-8")
        code, output = self.run_code()
        self.assertEqual(code, 0)
        self.assertIn(f"above {MAX_CODE_LINE_CHARS}", output)
        self.assertEqual(
            json.loads((self.folder / "code.json").read_text(encoding="utf-8"))["size"], MIN_VIEW_TEXT_SIZE
        )
