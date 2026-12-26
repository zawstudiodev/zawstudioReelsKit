import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from reelskit.cli.app import main
from reelskit.project.caption_keywords import CAPITALS, NAME, NUMBER, mark, suggest

MARKED = {
    "Każdy dostał 25 zł rabatu na Kraków!": "Każdy dostał *25 zł* rabatu na *Kraków*!",
    "Pay 1 000 PLN by 15.01.2027, not $25": "Pay *1 000 PLN* by *15.01.2027*, not *$25*",
    "Ma 3 km, 25 tys. zł, 5G i -20%.": "Ma *3 km*, *25 tys. zł*, *5G* i *-20%*.",
    "From 10:30\N{EN DASH}12:00 in New York": "From *10:30\N{EN DASH}12:00* in *New York*",
    "Meet us in New\nYork.": "Meet us in *New\nYork*.",
    "We ship COVID-19 tests with (VAT)": "We ship *COVID-19* tests with (*VAT*)",
    "I think I'm here. Nobody knows A or B": "I think I'm here. Nobody knows A or B",
    "- Are you Anna?\n- No. Call Ola: Now!": "- Are you *Anna*?\n- No. Call *Ola*: Now!",
    "-Kraków calls": "-Kraków calls",
    "BIG NEWS IN 24 H": "BIG NEWS IN *24 H*",
    "Hot :NEWS: from Anna": "Hot :NEWS: from *Anna*",
    "See zawstudio.pl, no key word": "See zawstudio.pl, no key word",
    "Only *this* word, not 25 or Anna": "Only *this* word, not 25 or Anna",
    "": "",
}


class SuggestionTests(unittest.TestCase):
    def test_numbers_names_and_capital_letters_are_marked(self) -> None:
        for text, marked in MARKED.items():
            with self.subTest(text):
                self.assertEqual(mark(text), marked)

    def test_every_suggestion_has_its_place_and_reason(self) -> None:
        text = "Now 50% off for Anna Nowak and NATO"
        found = [(text[word.start : word.end], word.reason) for word in suggest(text)]
        self.assertEqual(found, [("50%", NUMBER), ("Anna Nowak", NAME), ("NATO", CAPITALS)])


class CommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.output = self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.errors = self.enterContext(contextlib.redirect_stderr(io.StringIO()))
        main(["init", "reel"])
        self.data = Path("work/projects/reel/data")
        self.target = self.data / "captions.json"
        words = [{"text": "Only", "start": 1}, {"text": "25", "start": 1.2}, {"text": "zł", "start": 1.5}]
        self.items = [
            {"start": 0, "end": 1, "text": "Hello from\nNew York", "color": "red"},
            {"start": 1, "end": 2, "text": "Only 25 zł", "words": words},
        ]
        self.write(*self.items)

    def write(self, *items: object) -> None:
        self.target.write_text(json.dumps({"captions": items}), encoding="utf-8")
        self.before = self.target.read_bytes()

    def captions(self, *options: str) -> int:
        return main(["captions", str(self.data.parent), *options])

    def test_suggestions_change_nothing(self) -> None:
        self.assertEqual(self.captions("--suggest-keywords"), 0)
        self.assertRegex(self.output.getvalue(), r"1 +0:00\.000 +New York +name\n2 +0:01\.000 +25 zł +number\n")
        self.assertIn("2 key words suggested, nothing was saved", self.output.getvalue())
        self.assertEqual(self.target.read_bytes(), self.before)
        self.assertEqual([path for path in self.data.iterdir() if "captions" in path.name], [self.target])

    def test_marks_are_saved_only_with_their_own_option(self) -> None:
        self.assertEqual(self.captions("--mark-keywords"), 0)
        first, second = self.items
        expected = [first | {"text": "Hello from\n*New York*"}, second | {"text": "Only *25 zł*"}]
        self.assertEqual(json.loads(self.target.read_text(encoding="utf-8")), {"captions": expected})
        self.assertEqual((self.data / "captions.backup-1.json").read_bytes(), self.before)
        self.assertIn("they stay as they are: color", self.errors.getvalue())
        self.write(expected[1])
        self.assertEqual(self.captions(), 0)
        self.assertEqual(self.captions("--mark-keywords"), 0)
        self.assertIn("no key words to suggest in", self.output.getvalue())
        self.assertEqual(self.target.read_bytes(), self.before)

    def test_program_gets_the_suggestions_as_values(self) -> None:
        self.assertEqual(main(["--json", "captions", str(self.data.parent), "--suggest-keywords"]), 0)
        report = json.loads(self.output.getvalue()[self.output.getvalue().index("\n{") :])
        row = {"caption": "2", "time": "0:01.000", "words": "25 zł", "reason": "number"}
        self.assertEqual(report["data"]["keywords"][1], row)

    def test_other_options_are_refused(self) -> None:
        for options, message in (
            (("text.srt", "--mark-keywords"), "import text.srt first"),
            (("--replace", "--suggest-keywords"), "work alone"),
            (("--shift", "1", "--mark-keywords"), "work alone"),
        ):
            with self.subTest(options=options):
                self.assertEqual(self.captions(*options), 2)
                self.assertIn(message, self.errors.getvalue())
                self.assertEqual(self.target.read_bytes(), self.before)
