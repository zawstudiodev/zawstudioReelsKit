import contextlib
import io
import json
import subprocess
import tempfile
import unittest
import unittest.mock as mock
from pathlib import Path

from reelskit.cli.app import main
from reelskit.project import spelling


def entry(text: str, language: str = "pl") -> spelling.Text:
    return spelling.Text("data/film.json", "scene 1", text, language)


class SpellTests(unittest.TestCase):
    def setUp(self) -> None:
        self.project = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(contextlib.chdir(self.project))
        (self.project / "data").mkdir()

    def write(self, name: str, content: object) -> None:
        (self.project / name).write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")

    def test_typing_mistakes_have_suggestions(self) -> None:
        found = list(spelling.typing_findings(entry('To  jest jest "tu"')))
        self.assertEqual([finding.suggestion for finding in found], ["'To jest'", "'jest'", "„tu”"])
        self.assertEqual(list(spelling.typing_findings(entry("Słowo „tak”, 5 5"))), [])
        self.assertEqual(len(list(spelling.typing_findings(entry("„tak", "pl")))), 1)
        self.assertEqual(list(spelling.typing_findings(entry("“yes”", "en"))), [])

    def test_both_languages_are_read_with_their_places(self) -> None:
        self.write("data/film.json", {"scenes": [{"text": "Zażółć"}, {"texts": [{"text": "a"}, {"text": "b"}]}]})
        self.write("data/captions.en.json", {"captions": [{"start": 0, "end": 1, "text": "*Hello*"}]})
        texts = spelling.texts_of(self.project)
        self.assertEqual(
            {(text.place, text.language) for text in texts},
            {("scene 1", "pl"), ("scene 2, text 1", "pl"), ("scene 2, text 2", "pl"), ("caption 1", "en")},
        )
        self.assertIn("Hello", [text.text for text in texts])

    def test_hunspell_answers_skip_known_words(self) -> None:
        answer = b"banner\n& helo 2 1: hello, halo\n# ZAWStudio 1\n\n"
        done = subprocess.CompletedProcess([], 0, answer)
        with mock.patch("subprocess.run", return_value=done):
            found = spelling.dictionary_findings(
                [entry("helo ZAWStudio", "en")], frozenset({"zawstudio"}), "hunspell", "en_US"
            )
        self.assertEqual(
            [(finding.problem, finding.suggestion) for finding in found], [("unknown word 'helo'", "hello, halo")]
        )

    def test_command_reports_and_changes_nothing(self) -> None:
        self.write("data/film.json", {"scenes": [{"text": "the the end"}]})
        before = (self.project / "data" / "film.json").read_bytes()
        out = io.StringIO()
        with mock.patch.object(spelling, "find_hunspell", lambda: None), contextlib.redirect_stdout(out):
            code = main(["spell", str(self.project)])
        self.assertEqual(code, 1)
        self.assertIn("scene 1", out.getvalue())
        self.assertEqual((self.project / "data" / "film.json").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
