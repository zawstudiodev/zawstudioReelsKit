import contextlib
import json
import tempfile
import unittest
import unittest.mock as mock
from pathlib import Path

from reelskit.cli.app import main
from reelskit.project.cut_list import Cut, load, path_of, read_list, save
from reelskit.sound.fillers import FILLER, FILLERS, REPEATED_TAKE, find
from reelskit.sound.words import SpokenWord
from support import quiet, touch


def words(text: str, start: float = 0.0) -> list[SpokenWord]:
    return [SpokenWord(word, start + n * 0.5, start + n * 0.5 + 0.4) for n, word in enumerate(text.split())]


class FindTests(unittest.TestCase):
    def test_drawn_out_fillers_in_both_languages(self) -> None:
        found = find(words("Ummm, yyy we have 100 mm"), [*FILLERS["en"], *FILLERS["pl"]])
        self.assertEqual(["Ummm,", "yyy", "mm"], [one.text for one in found])
        self.assertEqual({FILLER}, {one.reason for one in found})

    def test_single_letters_and_phrases(self) -> None:
        self.assertEqual([], find(words("y e m"), FILLERS["pl"]))
        self.assertEqual(["you know"], [one.text for one in find(words("so you know it"), ["you know"])])

    def test_all_takes_but_the_last(self) -> None:
        said = words("We open the shop. We open the shop. We open the shop on Monday.")
        found = [one for one in find(said, []) if one.reason == REPEATED_TAKE]
        self.assertEqual([0.0, 2.0], [one.start for one in found])

    def test_a_take_that_comes_much_later_stays(self) -> None:
        said = words("We open the shop.") + words("We open the shop.", 60)
        self.assertEqual([], find(said, []))


class CommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.project = Path("work", "projects", "talk")
        touch(self.project / "video" / "talk.mp4")
        save(self.project, [Cut("video/talk.mp4", 0, 10)])

    def run_find(self, *options: str, said: str = "So um we start", code: int = 0) -> None:
        with (
            mock.patch("reelskit.cli.fillers.speech.prepare", return_value=True),
            mock.patch("reelskit.cli.fillers.find_words", return_value=words(said)),
            quiet(),
        ):
            self.assertEqual(code, main(["cut", str(self.project), "--find-fillers", *options]))

    def own_words(self, lists: dict[str, object]) -> None:
        path = self.project / "data" / "fillers.json"
        path.write_text(json.dumps(lists), encoding="utf-8")

    def test_own_words_of_the_project_extend_the_lists(self) -> None:
        self.own_words({"pl": ["znaczy"], "en": ["you know"]})
        self.run_find(said="znaczy um yyy you know we start")
        found = [mark.text for mark in read_list(self.project).marks]
        self.assertEqual(["znaczy", "um", "yyy", "you know"], found)
        self.run_find("--language", "pl-PL", said="znaczy um yyy you know we start")
        self.assertEqual(["znaczy", "yyy"], [mark.text for mark in read_list(self.project).marks])

    def test_another_language_needs_its_own_list(self) -> None:
        self.run_find("--language", "de", said="also ähm wir", code=2)
        self.own_words({"de": ["ähm"]})
        self.run_find("--language", "de", said="also ähm wir")
        self.assertEqual(["ähm"], [mark.text for mark in read_list(self.project).marks])

    def test_marks_cut_only_after_a_person_confirms(self) -> None:
        self.run_find()
        (mark,) = read_list(self.project).marks
        self.assertEqual((FILLER, "um", False), (mark.reason, mark.text, mark.remove))
        self.assertEqual((Cut("video/talk.mp4", 0, 10),), load(self.project))
        data = json.loads(path_of(self.project).read_text(encoding="utf-8"))
        data["marks"][0]["remove"] = True
        path_of(self.project).write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual([(0, 0.5), (0.9, 10)], [(cut.from_, cut.to) for cut in load(self.project)])
        self.run_find()
        self.assertTrue(read_list(self.project).marks[0].remove)
