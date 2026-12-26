from __future__ import annotations

import unittest

from reelskit.project.typography import QUOTES, Finding, double_spaces, repeated_words, wrong_quotations


def nothing(_: str) -> bool:
    return False


def shown(findings: list[Finding]) -> list[tuple[str, tuple[str, ...]]]:
    return [(finding.text, finding.suggestions) for finding in findings]


class SpaceTests(unittest.TestCase):
    def test_double_space_between_words(self) -> None:
        found = list(double_spaces("Nowy  sklep w\u00a0 Gdańsku"))
        self.assertEqual(shown(found), [("Nowy  sklep", ("Nowy sklep",)), ("w\u00a0 Gdańsku", ("w Gdańsku",))])
        self.assertEqual([finding.start for finding in found], [4, 13])

    def test_spaces_at_the_start_and_end_of_a_line_are_right(self) -> None:
        self.assertEqual(list(double_spaces("  - a list  \n  with a line break  ")), [])


class RepeatedWordTests(unittest.TestCase):
    def test_word_that_stands_twice(self) -> None:
        cases = {"To jest jest film": "jest", "The the end": "The", "can't can't": "can't", "że\nże": "że"}
        for text, right in cases.items():
            with self.subTest(text=text):
                self.assertEqual([finding.suggestions for finding in repeated_words(text, nothing)], [(right,)])

    def test_words_that_only_look_repeated(self) -> None:
        for text in ("no, no", "10 10", "Baden Baden-Baden", "this is", "a so-so so"):
            with self.subTest(text=text):
                self.assertEqual(list(repeated_words(text, nothing)), [])

    def test_repetition_that_the_user_wants(self) -> None:
        self.assertEqual(list(repeated_words("very very good", "very very".__eq__)), [])


class QuotationTests(unittest.TestCase):
    def test_marks_of_a_typewriter_and_of_another_language(self) -> None:
        cases = {
            ("pl", 'Zobacz "nowy" film'): ('"nowy"', ("„nowy”",)),
            ("pl", "Zobacz “nowy” film"): ("“nowy”", ("„nowy”",)),
            ("pl", ",,nowy''"): (",,nowy''", ("„nowy”",)),
            ("en", "A „new” film"): ("„new”", ("“new”",)),
            ("de", "Ein „neuer” Film"): ("„neuer”", ("„neuer“",)),
            (None, 'A "new" film'): ('"new"', ("“new”", "„new”")),
        }
        for (language, text), (wrong, right) in cases.items():
            with self.subTest(text=text):
                self.assertEqual(shown(list(wrong_quotations(text, language))), [(wrong, right)])

    def test_right_marks(self) -> None:
        for language, pairs in QUOTES.items():
            for pair in pairs:
                with self.subTest(language=language, pair=pair):
                    self.assertEqual(list(wrong_quotations(f"a {pair[0]}b{pair[1]} c", language)), [])
        self.assertEqual(list(wrong_quotations("„a «b» c”, “d” and »e«", None)), [])

    def test_only_the_inner_quotation_is_wrong(self) -> None:
        found = list(wrong_quotations('„a "b" c”', "pl"))
        self.assertEqual(shown(found), [('"b"', ("„b”",))])
        self.assertEqual(found[0].start, 3)

    def test_long_quotation_is_shortened_and_can_have_two_lines(self) -> None:
        (found,) = wrong_quotations('"The first line of a text\nand the second line of a text"', "en")
        self.assertEqual(found.text, '"The first line of a...line of a text"')

    def test_mark_without_a_pair_shows_whole_words_around_it(self) -> None:
        (found,) = wrong_quotations("Przyjdźcie do nas na „kawę i ciasto z owocami", "pl")
        self.assertEqual((found.kind, found.text), ("open_quote", "do nas na „kawę i ciasto z"))
        self.assertEqual(found.suggestions, ("do nas na kawę i ciasto z",))

    def test_size_in_inches_has_no_quotation(self) -> None:
        self.assertEqual(list(wrong_quotations('A 27" and a 32" screen', "en")), [])
