import contextlib
import io
import json
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.cli.app import main
from reelskit.motion.camera import MotionError
from reelskit.motion.page_texts import PageText, PageTexts
from reelskit.project.spelling import OWN_WORDS
from support import scene, touch

PROJECT = Path("work/projects/reel")
CAPTIONS = PROJECT / "data" / "captions.json"
FILM = PROJECT / "data" / "film.json"
PAGE = "work/projects/reel/film/index.html"
SPEC = {"duration_s": 4, "fps": 30, "size": [1080, 1920], "background": "#000000", "font": "font.ttf"}
WORDS = {"pl": {"nowy": "novy", "zestaw": "zestav"}, "en": {"receive": "recieve", "films": "filsm", "the": "teh"}}


class Words:
    """A dictionary with a few words, each with one wrong spelling."""

    def __init__(self, words: dict[str, str]) -> None:
        self._words = words

    def knows(self, word: str) -> bool:
        return word.lower() in self._words

    def suggest(self, word: str) -> Sequence[str]:
        return [right for right, wrong in self._words.items() if wrong == word.lower()]


class SpellCommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        dictionaries = {language: Words(words) for language, words in WORDS.items()}
        opened = mock.patch("reelskit.cli.spell.open_dictionaries", return_value=(dictionaries, []))
        self.open = self.enterContext(opened)
        self.survey = self.enterContext(mock.patch("reelskit.cli.spell.survey", return_value=PageTexts((), False)))
        PROJECT.mkdir(parents=True)

    def write(self, *captions: str, scenes: Sequence[str] = (), post: str = "") -> None:
        items = [{"start": second, "end": second + 1, "text": text} for second, text in enumerate(captions)]
        if captions:
            touch(CAPTIONS, json.dumps({"captions": items}).encode())
        if scenes:
            texts = [scene(text=text, start=second, end=second + 1) for second, text in enumerate(scenes)]
            touch(FILM, json.dumps(SPEC | {"scenes": texts}).encode())
        if post:
            touch(PROJECT / "publish.md", post.encode())

    def write_page(self) -> None:
        touch(Path(PAGE))
        touch(PROJECT / "data" / "motion.json", json.dumps({"page": PAGE, "duration": 4}).encode())

    def run_reels(self, *options: str, project: Path = PROJECT) -> tuple[int, str, str]:
        output, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            code = main(["spell", str(project), *options])
        return code, output.getvalue(), errors.getvalue()

    def run_json(self, *options: str) -> dict[str, Any]:
        code, output, _ = self.run_reels("--language", "pl", "en", "--json", *options)
        content: dict[str, Any] = json.loads(output)
        self.assertEqual(content["ok"], code == 0)
        return content

    def test_two_languages_are_checked_in_one_run(self) -> None:
        self.write("Novy", "zestaw", scenes=["Recieve films"], post="Nowy zestaw\n\nReceive filsm\n")
        code, output, errors = self.run_reels("--language", "pl", "en")
        self.assertEqual(code, 1)
        self.assertEqual(
            errors.splitlines(),
            [
                f'[FAIL] unknown word in {FILM.as_posix()}, scene 1: "Recieve", did you mean "receive"?',
                f'[FAIL] unknown word in {CAPTIONS.as_posix()}, caption 1 at 0:00.000: "Novy", did you mean "nowy"?',
                f'[FAIL] unknown word in {PROJECT.as_posix()}/publish.md, line 3: "filsm", did you mean "films"?',
            ],
        )
        self.assertEqual(
            output,
            "Note: write names and special words that are right in work/dictionary.txt, one in each line.\n",
        )

    def test_no_file_changes(self) -> None:
        self.write("Novy  zestaw", scenes=["The the films"], post='"Recieve"\n')
        before = {file: file.read_bytes() for file in Path().rglob("*") if file.is_file()}
        self.assertEqual(self.run_reels("--language", "pl", "en")[0], 1)
        self.assertEqual({file: file.read_bytes() for file in Path().rglob("*") if file.is_file()}, before)

    def test_every_finding_has_its_place_and_a_suggestion(self) -> None:
        self.write("Nowy", "novy  zestaw", post='"Receive the the films\n')
        data = self.run_json()["data"]
        post = {"file": f"{PROJECT.as_posix()}/publish.md", "place": "line 1", "at_s": None}
        caption = {"file": CAPTIONS.as_posix(), "place": "caption 2 at 0:01.000", "at_s": 1}
        self.assertEqual((data["languages"], data["texts"]), (["pl", "en"], 3))
        self.assertEqual(
            data["findings"],
            [
                {"kind": "word", **caption, "text": "novy", "suggestions": ["nowy"]},
                {"kind": "space", **caption, "text": "novy  zestaw", "suggestions": ["novy zestaw"]},
                {"kind": "open_quote", **post, "text": '"Receive the the', "suggestions": ["Receive the the"]},
                {"kind": "repeated", **post, "text": "the the", "suggestions": ["the"]},
            ],
        )

    def test_good_texts_pass(self) -> None:
        self.write("Nowy zestaw", post="Receive the films\n")
        expected = "[OK] no mistakes found, texts checked: 2, languages: pl, en\n"
        self.assertEqual(self.run_reels("--language", "pl", "en"), (0, expected, ""))

    def test_own_words_are_right_in_every_project(self) -> None:
        self.write("Nowy Zawfilm")
        self.assertEqual(self.run_reels("--language", "pl")[0], 1)
        touch(OWN_WORDS, b"Zawfilm\n")
        self.assertEqual(self.run_reels("--language", "pl")[0], 0)

    def test_language_of_the_project_is_used_without_the_option(self) -> None:
        self.write("Nowy zestaw")
        touch(PROJECT / "data" / "reel.json", b'{"languages": ["pl", "pl"]}')
        for options, languages in (((), ["pl"]), (("--language", "en"), ["en"])):
            with self.subTest(languages=languages):
                self.run_reels(*options)
                self.assertEqual(self.open.call_args.args, (languages, Path.cwd()))

    def test_without_a_language_the_other_checks_still_run(self) -> None:
        self.open.return_value = ({}, [])
        self.write("Nowy  zestaw")
        code, _, errors = self.run_reels()
        self.assertEqual(code, 1)
        self.assertIn("[WARN] the spelling was not checked: add --language pl en, or ", errors)
        self.assertIn("[FAIL] double space in work/projects/reel/data/captions.json, caption 1 at 0:00.000: ", errors)
        self.write("Nowy zestaw")
        code, output, errors = self.run_reels()
        self.assertEqual((code, output), (0, "[OK] no mistakes found, texts checked: 1\n"))
        self.assertIn("[WARN] the spelling was not checked", errors)

    def test_missing_dictionary_fails_after_the_other_checks(self) -> None:
        self.open.return_value = ({}, ["no de dictionary: save it"])
        self.write("Nowy nowy zestaw")
        code, output, errors = self.run_reels("--language", "de")
        self.assertEqual((code, output), (1, ""))
        self.assertIn('caption 1 at 0:00.000: "Nowy nowy", write "Nowy"\n[FAIL] no de dictionary: save it\n', errors)

    def test_wrong_language_is_refused(self) -> None:
        self.write("Nowy zestaw")
        self.assertIn(
            "[FAIL] --language: unknown code 'polish', write one such as pl or en-GB",
            self.run_reels("--language", "polish")[2],
        )
        touch(PROJECT / "data" / "reel.json", b'{"languages": "pl"}')
        expected = '[FAIL] reel.json: languages must be a list of codes, such as ["pl", "en"]'
        self.assertIn(expected, self.run_reels()[2])

    def test_page_texts_that_the_files_do_not_have(self) -> None:
        self.write("Novy zestaw")
        self.write_page()
        self.survey.return_value = PageTexts((PageText(0, "Novy zestaw"), PageText(2.5, "Teh films")), True)
        content = self.run_json()
        self.assertEqual(
            [(found["file"], found["place"], found["text"]) for found in content["data"]["findings"]],
            [(CAPTIONS.as_posix(), "caption 1 at 0:00.000", "Novy"), (PAGE, "0:02.500", "Teh")],
        )
        self.assertEqual(
            [message["code"] for message in content["messages"]],
            ["spelling.page_not_read", "spelling.word", "spelling.word", "spelling.own_words"],
        )

    def test_page_that_a_browser_cannot_show_fails_after_the_other_checks(self) -> None:
        self.write("Nowy  zestaw")
        self.write_page()
        self.survey.side_effect = MotionError("Chromium is not installed. Run: playwright install chromium")
        content = self.run_json()
        codes = [message["code"] for message in content["messages"]]
        self.assertEqual(codes, ["spelling.space", "spelling.page_not_checked"])

    def test_page_without_text_is_named(self) -> None:
        self.write(post="Nowy zestaw")
        self.write_page()
        code, output, _ = self.run_reels("--language", "pl")
        self.assertEqual(code, 0)
        self.assertIn("Note: the film page has no text that the browser can read", output)

    def test_composition_is_named(self) -> None:
        self.write(scenes=["Nowy zestaw"])
        film = json.loads(FILM.read_text(encoding="utf-8")) | {"composition": PAGE, "provider": "hyperframes"}
        touch(FILM, json.dumps(film).encode())
        touch(Path(PAGE))
        code, output, errors = self.run_reels("--language", "pl")
        self.assertEqual((code, errors), (0, ""))
        self.assertIn(f"Note: the texts of the composition are not checked, read them yourself in {PAGE}.\n", output)

    def test_project_without_texts(self) -> None:
        code, _, errors = self.run_reels("--language", "pl")
        self.assertEqual(code, 2)
        self.assertIn("[FAIL] no texts to check in ", errors)

    def test_missing_project(self) -> None:
        code, _, errors = self.run_reels(project=Path("work/projects/other"))
        self.assertEqual(code, 2)
        self.assertRegex(errors, r"^\[FAIL\] no such project: work.projects.other\n$")


if __name__ == "__main__":
    unittest.main()
