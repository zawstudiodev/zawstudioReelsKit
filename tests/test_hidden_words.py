import unittest

from reelskit.project.hidden_words import FIRST_LETTER, STYLES, composed, find, has_letters, hide


def hidden(entry: str, *texts: str, style: str = STYLES[0]) -> list[str]:
    places = find([entry], texts).places
    return [hide(composed(text), own, style) for text, own in zip(texts, places, strict=True)]


class HiddenWordTests(unittest.TestCase):
    def test_whole_words_are_hidden_in_any_case_and_keep_their_signs(self) -> None:
        for entry, text, expected in (
            ("damn", "Damn, that DAMN bread!", "****, that **** bread!"),
            ("damn", "goddamn damned dam", "goddamn damned dam"),
            ("Smith", "Anna Smith's shop", "Anna *****'s shop"),
            ("Smith", "Smith-Jones", "*****-Jones"),
            ("żółć", "ŻÓŁĆ i „żółć”", "**** i „****”"),
            ("cafe\u0301", "Café", "****"),
            ("Café", "cafe\u0301 now", "**** now"),
            ("don't", "I don't know", "I ***** know"),
            ("a+b", "so a - b it is", "so * * * it is"),
            ("田中", "私は田中です", "私は**です"),
        ):
            with self.subTest(entry=entry, text=text):
                self.assertEqual(hidden(entry, text), [expected])

    def test_star_stands_for_any_part_of_a_word(self) -> None:
        text = "Smith Smiths Blacksmith Smi"
        for entry, expected in (
            ("smith*", "***** ****** Blacksmith Smi"),
            ("*smith", "***** Smiths ********** Smi"),
            ("*smith*", "***** ****** ********** Smi"),
            ("s*s", "Smith ****** Blacksmith Smi"),
        ):
            with self.subTest(entry):
                self.assertEqual(hidden(entry, text), [expected])

    def test_number_is_found_in_every_way_to_write_it(self) -> None:
        for text, expected in (
            ("Call 600 700 800 now", "Call *** *** *** now"),
            ("Call 600-700-800.", "Call ***********."),
            ("600700800", "*********"),
            ("+48 600 700 800", "+48 *** *** ***"),
            ("1600700800", "1600700800"),
            ("600 700 80", "600 700 80"),
        ):
            for entry in ("600700800", "600 700 800", "600-700-800"):
                with self.subTest(entry=entry, text=text):
                    self.assertEqual(hidden(entry, text), [expected])

    def test_name_that_is_split_between_two_captions_is_found(self) -> None:
        self.assertEqual(hidden("Anna Smith", "This is Anna", "Smith from Leeds"), ["This is ****", "***** from Leeds"])
        self.assertEqual(hidden("Anna Smith", "This is Anna\nSmith."), ["This is ****\n*****."])
        self.assertEqual(hidden("Anna Smith", "Anna and Smith"), ["Anna and Smith"])

    def test_first_letter_stays_but_never_a_digit_or_a_whole_word(self) -> None:
        for entry, text, expected in (
            ("damn", "Damn it", "D*** it"),
            ("Anna Smith", "Anna Smith", "A*** S****"),
            ("600700", "600 700", "*** ***"),
            ("x", "the x", "the *"),
        ):
            with self.subTest(entry):
                self.assertEqual(hidden(entry, text, style=FIRST_LETTER), [expected])

    def test_words_that_stand_nowhere_are_named(self) -> None:
        found = find(["damn", "Smith", "bread"], ["damn good", "", "bread"])
        self.assertEqual(found.unused, ("Smith",))
        self.assertEqual(found.places, (((0, 4),), (), ((0, 5),)))
        self.assertEqual(find(["damn"], []).unused, ("damn",))

    def test_entries_that_share_letters_become_one_place(self) -> None:
        self.assertEqual(find(["Anna Smith", "Smith Jones"], ["Anna Smith Jones"]).places, (((0, 16),),))

    def test_entry_needs_a_letter_or_a_digit(self) -> None:
        for entry, expected in (("a", True), ("7", True), ("田", True), ("", False), ("***", False), (" _ ", False)):
            with self.subTest(entry):
                self.assertEqual(has_letters(entry), expected)


if __name__ == "__main__":
    unittest.main()
