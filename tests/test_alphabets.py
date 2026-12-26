import tempfile
import unittest
from pathlib import Path

from reelskit.film.font import Font, load_font
from reelskit.project.alphabets import LANGUAGES, POLISH, letters, missing_letters
from support import ROOT, tiny_font, touch

LATIN = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
ACCENTS = "ąćęłńóśźżĄĆĘŁŃÓŚŹŻ"


class AlphabetTests(unittest.TestCase):
    def setUp(self) -> None:
        self.file = Path(self.enterContext(tempfile.TemporaryDirectory())) / "Test.ttf"

    def font(self, characters: str) -> Font:
        return load_font(touch(self.file, tiny_font(characters)))

    def test_letters_have_both_sizes_once(self) -> None:
        self.assertEqual(sorted(letters("English")), sorted(LATIN))
        self.assertEqual(sorted(letters(POLISH)), sorted(LATIN + ACCENTS))
        for language in LANGUAGES:
            with self.subTest(language):
                self.assertEqual(len(letters(language)), len(set(letters(language))))
        self.assertIn("ß", letters("German"))
        self.assertIn("İ", letters("Turkish"))

    def test_each_missing_letter_is_named(self) -> None:
        missing = missing_letters(self.font(LATIN + ACCENTS.replace("ł", "").replace("Ż", "")))
        self.assertEqual((missing["English"], missing[POLISH]), ([], ["ł", "Ż"]))
        self.assertIn("ж", missing["Russian"])
        self.assertEqual(missing_letters(self.font(LATIN + ACCENTS))[POLISH], [])

    def test_letter_from_parts_counts_as_missing(self) -> None:
        missing = missing_letters(self.font(LATIN + ACCENTS.replace("ż", "") + "\u0307"))
        self.assertEqual(missing[POLISH], ["ż"])

    def test_font_of_the_examples_has_all_polish_letters(self) -> None:
        missing = missing_letters(load_font(ROOT / "examples/assets/fonts/ArchivoBlack-Regular.ttf"))
        self.assertEqual((missing[POLISH], missing["German"], missing["Czech"]), ([], [], []))
        self.assertTrue(missing["Greek"])
