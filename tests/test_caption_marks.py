import unittest

from reelskit.project.caption_marks import has_sign, key_words, pictures, plain, plain_words

CASES: dict[str, tuple[str, list[str], list[str]]] = {
    "Now *free* for all": ("Now free for all", [], ["free"]),
    "*Zażółć* gęślą *jaźń*!": ("Zażółć gęślą jaźń!", [], ["Zażółć", "jaźń"]),
    "Only *25 zł* today": ("Only 25 zł today", [], ["25 zł"]),
    "Meet *New\nYork*": ("Meet New\nYork", [], ["New\nYork"]),
    '(*really*), "*so*" *it*\'s': ('(really), "so" it\'s', [], ["really", "so", "it"]),
    "Hot :fire: news": ("Hot news", ["fire"], []),
    ":Fire: hot": ("hot", ["fire"], []),
    "Hot:fire:": ("Hot:fire:", [], []),
    "Hot :fire:, new :my-logo_2:!": ("Hot, new!", ["fire", "my-logo_2"], []),
    ":fire::fire: twice": ("twice", ["fire", "fire"], []),
    "First line\n:fire:\nlast line": ("First line\nlast line", ["fire"], []),
    "The *hot :fire: news*": ("The hot news", ["fire"], ["hot news"]),
    "2*3*4 is 24": ("2*3*4 is 24", [], []),
    "2 * 3 * 4": ("2 * 3 * 4", [], []),
    "* a list * of stars": ("* a list * of stars", [], []),
    "**bold** and *": ("**bold** and *", [], []),
    "word*s* and a *lonely one": ("word*s* and a *lonely one", [], []),
    "At 10:30:45, ratio 9:16:1": ("At 10:30:45, ratio 9:16:1", [], []),
    "Anna: hello :) or :25:": ("Anna: hello :) or :25:", [], []),
    "żółw:fire: :ogień:": ("żółw:fire: :ogień:", [], []),
}


class MarksTests(unittest.TestCase):
    def test_marks_are_read_and_leave_a_clean_text(self) -> None:
        for text, expected in CASES.items():
            with self.subTest(text):
                self.assertEqual((plain(text), pictures(text), key_words(text)), expected)

    def test_text_without_marks_keeps_its_spaces(self) -> None:
        for text in ("", "  two  spaces ", "line \n\n line", "tab\tand :no mark:"):
            with self.subTest(text):
                self.assertEqual(plain(text), text)

    def test_words_of_a_text_lose_the_same_marks(self) -> None:
        for text, expected in CASES.items():
            with self.subTest(text):
                self.assertEqual("".join(plain_words(text, text.split())), "".join(expected[0].split()))
        words = ["Save", "*50%", "now*", ":fire:,", ":fire:", "2*3"]
        self.assertEqual(plain_words(" ".join(words), words), ["Save", "50%", "now", ",", "", "2*3"])

    def test_word_with_a_sign_is_found(self) -> None:
        for word in ("*free*", "*25", "zł*", ":fire:", "now:)*"):
            self.assertTrue(has_sign(word), word)
        for word in ("free", "10:30", "ANNA:", ":)"):
            self.assertFalse(has_sign(word), word)
