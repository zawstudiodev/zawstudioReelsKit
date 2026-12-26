import json
import tempfile
import unittest
from pathlib import Path

from reelskit.project import filler_words
from reelskit.schema import SpecError
from reelskit.sound.fillers import WORDS
from support import touch


class FillerWordTests(unittest.TestCase):
    def setUp(self) -> None:
        self.project = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def write(self, lists: object) -> None:
        touch(self.project / "data" / "fillers.json", json.dumps(lists).encode())

    def test_lists_of_the_kit(self) -> None:
        self.assertEqual(filler_words.load(self.project, "en"), WORDS["en"])
        self.assertEqual(filler_words.load(self.project, "pl"), WORDS["pl"])
        self.assertEqual(filler_words.load(self.project, "de"), ())

    def test_project_adds_words_and_languages(self) -> None:
        self.write({"en": ["like", "you know", "um"], "de": ["äh"]})
        self.assertEqual(filler_words.load(self.project, "en"), (*WORDS["en"], "like", "you know"))
        self.assertEqual(filler_words.load(self.project, "de"), ("äh",))
        self.assertEqual(filler_words.load(self.project, "pl"), WORDS["pl"])

    def test_every_wrong_list_is_named(self) -> None:
        self.write({"English": ["um"], "en": "um", "pl": ["yyy", "..."], "de": [1]})
        with self.assertRaises(SpecError) as caught:
            filler_words.load(self.project, "en")
        problems = [
            "fillers.json: 'English' is not a language code such as en or pl",
            *(
                f'fillers.json: {language} must be a list of words, for example {{"en": ["like", "you know"]}}'
                for language in ("en", "pl", "de")
            ),
        ]
        self.assertEqual(caught.exception.problems, problems)

    def test_other_file(self) -> None:
        self.write(["um"])
        with self.assertRaises(ValueError):
            filler_words.load(self.project, "en")


if __name__ == "__main__":
    unittest.main()
