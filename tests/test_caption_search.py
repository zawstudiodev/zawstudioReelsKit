import contextlib
import json
import tempfile
import unittest
from pathlib import Path

from reelskit.project.caption_search import search
from support import touch

HOME = Path("work/projects")


def captions(*texts: str) -> bytes:
    found = [{"start": 4 - number, "end": 5 - number, "text": text} for number, text in enumerate(texts)]
    return json.dumps({"captions": found}).encode()


class SearchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))

    def test_matches_are_ordered_by_project_and_time(self) -> None:
        touch(HOME / "Beta" / "data" / "captions.json", captions("Zażółć\nGĘŚLĄ jaźń", "other", "gęślą"))
        touch(HOME / "alfa" / "data" / "captions.json", captions("Gęślą"))
        found = search(HOME, "  gęślą ")
        self.assertEqual(
            [(match.project, match.start) for match in found.matches], [("alfa", 4), ("Beta", 2), ("Beta", 4)]
        )
        self.assertEqual(len(search(HOME, "zażółć gęślą").matches), 1)
        self.assertEqual((found.projects, found.unreadable), (2, ()))

    def test_file_that_the_film_names_is_searched(self) -> None:
        film = {"captions": {"file": "work/projects/text/data/second.json"}}
        touch(HOME / "text" / "data" / "film.json", json.dumps(film).encode())
        touch(HOME / "text" / "data" / "second.json", captions("new words"))
        touch(HOME / "text" / "data" / "captions.json", captions("old words"))
        self.assertEqual([match.text for match in search(HOME, "words").matches], ["new words"])

    def test_damaged_project_does_not_hide_the_others(self) -> None:
        touch(HOME / "bad" / "data" / "captions.json", b"{")
        touch(HOME / "empty" / "brief.md")
        touch(HOME / "good" / "data" / "captions.json", captions("hello"))
        found = search(HOME, "hello")
        self.assertEqual([match.project for match in found.matches], ["good"])
        self.assertEqual([name for name, _ in found.unreadable], ["bad"])
        self.assertEqual(found.projects, 3)

    def test_empty_text_is_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, "give a text"):
            search(HOME, " \n ")


if __name__ == "__main__":
    unittest.main()
