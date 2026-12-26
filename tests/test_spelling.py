from __future__ import annotations

import importlib.util
import os
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path
from unittest import mock

from reelskit.project import spelling
from reelskit.project.spelling import OwnWords, Speller, find_dictionary, open_dictionaries, read_own_words
from reelskit.schema import SpecError
from support import touch

POLISH = "SET UTF-8\nTRY aeioółżźćńwktrz\nREP 1\nREP u ó\n"


class WordList:
    """Stands in for a Hunspell dictionary."""

    def __init__(self, words: str, **suggestions: str) -> None:
        self.words = set(words.split())
        self.suggestions = suggestions

    def knows(self, word: str) -> bool:
        return word in self.words or word.lower() in self.words

    def suggest(self, word: str) -> Sequence[str]:
        return tuple(self.suggestions.get(word, "").split())


PL = WordList("nowy film o kawie który ma biało czarny", ktury="który kury kutry kur")
EN = WordList("a new film about coffee don't it", cofee="coffee", ktury="jury")


def unknown(text: str, own: str = "") -> dict[str, tuple[str, ...]]:
    speller = Speller(["pl", "en"], {"pl": PL, "en": EN}, OwnWords(own.splitlines()))
    return {finding.text: finding.suggestions for finding in speller.unknown_words(text)}


class SpellerTests(unittest.TestCase):
    def test_word_of_no_language_gets_suggestions_of_the_language_of_its_text(self) -> None:
        self.assertEqual(unknown("Nowy film, ktury ma"), {"ktury": ("który", "kury", "kutry")})
        self.assertEqual(unknown("A new film about cofee"), {"cofee": ("coffee",)})

    def test_words_of_both_languages_are_right_in_one_text(self) -> None:
        self.assertEqual(unknown("Nowy film about coffee"), {})

    def test_what_is_not_a_word_of_a_language(self) -> None:
        text = "x 4K 24h `reels chck` <brr> https://zaw.studio/abc me@zaw.studio @zaw #kawaa :icon: zaw.studio a_b"
        self.assertEqual(unknown(text), {})

    def test_apostrophes_and_hyphens(self) -> None:
        self.assertEqual(unknown("don't don\u2019t biało-czarny"), {})
        self.assertEqual(list(unknown("biało-czorny")), ["biało-czorny"])

    def test_position_is_the_one_in_the_text(self) -> None:
        speller = Speller(["en"], {"en": EN}, OwnWords(["ZAWStudio"]))
        (found,) = speller.unknown_words("#abc ZAWStudio cofee")
        self.assertEqual(found.start, 15)

    def test_language_of_a_text(self) -> None:
        both = Speller(["pl", "en"], {"pl": PL, "en": EN}, OwnWords([]))
        self.assertEqual([both.language_of(text) for text in ("nowy film", "new film", "film")], ["pl", "en", "pl"])
        self.assertIsNone(Speller(["pl", "en"], {"pl": PL}, OwnWords([])).language_of("new film"))
        self.assertEqual(Speller(["pl"], {}, OwnWords([])).language_of("new film"), "pl")
        self.assertIsNone(Speller([], {}, OwnWords([])).language_of("new film"))

    def test_nothing_is_unknown_without_a_dictionary(self) -> None:
        self.assertEqual(list(Speller(["pl"], {}, OwnWords([])).unknown_words("ktury")), [])


class OwnWordTests(unittest.TestCase):
    def test_capital_letters_of_a_name_count(self) -> None:
        own = OwnWords(["ZAWStudio", "barista", "very very"])
        for text in ("ZAWStudio", "ZAWSTUDIO", "barista", "Barista", "BARISTA", "Very very", "very  very"):
            with self.subTest(text=text):
                self.assertTrue(own.accepts(text))
        for text in ("Zawstudio", "baristas", "very"):
            with self.subTest(text=text):
                self.assertFalse(own.accepts(text))

    def test_name_with_a_mistake_gets_the_right_name(self) -> None:
        self.assertEqual(unknown("Nowy film ZawStudio", "ZAWStudio"), {"ZawStudio": ("ZAWStudio",)})

    def test_name_of_several_words(self) -> None:
        self.assertEqual(unknown("film Kawa Zorvex", "Kawa Zorvex"), {})
        self.assertEqual(list(unknown("film Zorvex", "Kawa Zorvex")), ["Zorvex"])

    def test_file_with_comments_and_a_mark_at_its_start(self) -> None:
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.assertFalse(read_own_words(root).accepts("Zorvex"))
        file = touch(root / "work/dictionary.txt")
        file.write_text("\ufeffZorvex\n\n# names\n Żabka \n", encoding="utf-8")
        own = read_own_words(root)
        words = ("Zorvex", "Żabka", "names", "# names")
        self.assertEqual([word for word in words if own.accepts(word)], ["Zorvex", "Żabka"])
        file.write_bytes("Żabka".encode("cp1250"))
        with self.assertRaisesRegex(SpecError, "^work/dictionary.txt: is not saved as UTF-8, "):
            read_own_words(root)


class DictionaryFileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())) / "Żółty folder"
        self.folder = self.root / "work/dictionaries"
        system = self.root / "system"
        self.enterContext(mock.patch.object(spelling, "SYSTEM_FOLDER", system))
        self.enterContext(mock.patch.dict(os.environ, {"DICPATH": str(self.root / "own")}))

    def add(self, folder: Path, name: str) -> Path:
        touch(folder / f"{name}.aff")
        return touch(folder / f"{name}.dic")

    def test_country_of_a_language(self) -> None:
        for name in ("en_GB", "en_US", "pl_PL", "de_AT", "sk-SK"):
            self.add(self.folder, name)
        names = {"en": "en_US", "en-GB": "en_GB", "pl": "pl_PL", "de": "de_AT", "sk": "sk-SK"}
        for language, name in names.items():
            with self.subTest(language=language):
                self.assertEqual(find_dictionary(language, self.root), self.folder / f"{name}.dic")
        self.assertIsNone(find_dictionary("en-AU", self.root))

    def test_folder_of_the_user_comes_first(self) -> None:
        system = self.add(self.root / "system", "pl_PL")
        self.assertEqual(find_dictionary("pl", self.root), system)
        own = self.add(self.root / "own", "pl_PL")
        self.assertEqual(find_dictionary("pl", self.root), own)
        kit = self.add(self.folder, "pl_PL")
        self.assertEqual(find_dictionary("pl", self.root), kit)

    def test_half_a_dictionary_is_not_found(self) -> None:
        touch(self.folder / "pl_PL.dic")
        self.assertIsNone(find_dictionary("pl", self.root))

    def test_missing_dictionary_and_package_are_named(self) -> None:
        self.add(self.folder, "pl_PL")
        with mock.patch.object(importlib.util, "find_spec", return_value=None):
            found, problems = open_dictionaries(["pl", "cs"], self.root)
            self.assertEqual(open_dictionaries([], self.root), ({}, []))
        self.assertEqual(found, {})
        self.assertRegex(problems[0], "^no cs dictionary: save its .dic and .aff file in work/dictionaries, ")
        self.assertRegex(problems[1], r"^missing packages: chunspell\. Run: python -m pip install .+\[spell\]")

    @unittest.skipUnless(importlib.util.find_spec("hunspell"), "chunspell is not installed")
    def test_real_dictionary(self) -> None:
        file = self.add(self.folder, "pl_PL")
        file.with_suffix(".aff").write_text(POLISH, encoding="utf-8")
        file.write_text("2\nktóry\nżółty\n", encoding="utf-8")
        dictionary = open_dictionaries(["pl"], self.root)[0]["pl"]
        words = ("który", "Żółty", "ktury", "字")
        self.assertEqual([word for word in words if dictionary.knows(word)], ["który", "Żółty"])
        self.assertIn("który", dictionary.suggest("ktury"))


class LanguageTests(unittest.TestCase):
    def test_codes(self) -> None:
        self.assertEqual(spelling.language_problems(["pl", "en-GB", "sr_Latn_RS"]), [])
        self.assertEqual(
            spelling.language_problems(["polish", "../pl"]),
            [f"languages: unknown code '{code}', write one such as pl or en-GB" for code in ("polish", "../pl")],
        )
        for wrong in ("pl", [1], None):
            with self.subTest(wrong=wrong):
                self.assertRegex(spelling.language_problems(wrong)[0], "^languages must be a list of codes")
