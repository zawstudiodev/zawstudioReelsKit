import unittest

from reelskit import standards
from reelskit.project import cut_marks
from reelskit.project.cut_list import Cut
from reelskit.project.cut_marks import Mark
from reelskit.sound.words import SpokenWord

FILLERS = ("um", "uh")
TALK = "video/talk.mp4"


def said(*words: tuple[str, float, float]) -> list[SpokenWord]:
    return [SpokenWord(*word) for word in words]


def sentence(text: str, start: float) -> list[SpokenWord]:
    """Say a text with two words in a second."""
    return [SpokenWord(word, start + place / 2, start + (place + 1) / 2) for place, word in enumerate(text.split())]


class MarkTests(unittest.TestCase):
    def spans(self, *words: tuple[str, float, float]) -> list[tuple[float, float, str]]:
        marks = cut_marks.find(said(*words), FILLERS)
        return [(round(mark.start, 3), round(mark.end, 3), mark.text) for mark in marks]

    def test_one_of_two_pauses_stays(self) -> None:
        found = self.spans(("The", 1, 1.2), ("um,", 1.6, 2), ("bread", 2.3, 2.8))
        self.assertEqual(found, [(1.5, 2.2, "um,")])

    def test_words_without_a_pause_are_not_touched(self) -> None:
        found = self.spans(("The", 1, 1.6), ("um", 1.6, 2), ("bread", 2, 2.8), ("uh", 2.86, 3), ("is", 3.1, 3.3))
        self.assertEqual(found, [(1.6, 2, "um"), (2.83, 3.05, "uh")])

    def test_long_pause_after_a_filler_stays(self) -> None:
        found = self.spans(("um", 0.04, 0.5), ("bread", 1.2, 2), ("uh", 3, 4))
        self.assertEqual(found, [(0.02, 0.6, "um"), (2.9, 4.1, "uh")])

    def test_fillers_right_after_each_other_are_one_mark(self) -> None:
        found = self.spans(("Um,", 1, 1.3), ("uh,", 1.5, 1.8), ("um", 3, 3.2), ("now", 3.2, 3.5))
        self.assertEqual(found, [(0.9, 1.9, "Um, uh,"), (2.9, 3.2, "um")])

    def test_attempt_with_a_filler_is_one_mark_until_the_next_attempt(self) -> None:
        words = sentence("Hello. We open um on Monday at... We open on Monday at nine. Um bye.", 1)
        words[7:] = [SpokenWord(word.text, word.start + 2, word.end + 2) for word in words[7:]]
        found = cut_marks.find(words, FILLERS)
        self.assertEqual([mark.note for mark in found], ["repeated take: We open um on Monday at...", "filler: Um"])
        self.assertEqual((found[0].start, found[0].end), (1.5, 6.4))

    def test_attempt_that_starts_or_ends_with_a_filler(self) -> None:
        words = sentence("Um we open on uh we open on Monday.", 0)
        self.assertEqual([mark.text for mark in cut_marks.find(words, FILLERS)], ["Um", "we open on", "uh"])

    def test_signs_without_letters_are_no_words(self) -> None:
        self.assertEqual(cut_marks.find(sentence("... ... ... - ... ... ... -", 0), FILLERS), [])
        self.assertEqual(cut_marks.find([], FILLERS), [])

    def test_long_text_is_short_in_the_note(self) -> None:
        text = " ".join(f"word{number}" for number in range(30))
        mark = cut_marks.find(sentence(f"{text}. {text}.", 0), FILLERS)[0]
        self.assertLessEqual(len(mark.text), cut_marks.TEXT_LENGTH)
        self.assertRegex(mark.text, r"^word0 word1 .+ \.\.\.$")

    def test_limits(self) -> None:
        self.assertEqual((standards.MARK_MARGIN_S, standards.MIN_MARKED_PART_S), (0.1, 0.05))


class CutListTests(unittest.TestCase):
    def setUp(self) -> None:
        self.words = said(("Hi", 1, 1.4), ("um", 2, 2.4), ("there.", 2.4, 3), ("Uh", 5, 5.4), ("bye.", 5.4, 6))

    def add(self, *cuts: Cut) -> list[Cut]:
        return cut_marks.add(cuts, {TALK: self.words}, FILLERS)

    def test_every_mark_is_a_part_with_its_reason(self) -> None:
        found = self.add(Cut(TALK, 0, 4, speed=2, note="intro"), Cut("video/oven.mp4", 0, 9), Cut(TALK, 4, 8))
        self.assertEqual(
            found,
            [
                Cut(TALK, 0, 1.9, 2, "intro"),
                Cut(TALK, 1.9, 2.4, 2, "filler: um"),
                Cut(TALK, 2.4, 4, 2, "intro"),
                Cut("video/oven.mp4", 0, 9),
                Cut(TALK, 4, 4.9),
                Cut(TALK, 4.9, 5.4, note="filler: Uh"),
                Cut(TALK, 5.4, 8),
            ],
        )
        reasons = [cut_marks.reason_of(cut) for cut in found]
        self.assertEqual(reasons, ["", "filler", "", "", "", "filler", ""])

    def test_only_words_that_the_list_plays_count(self) -> None:
        self.assertEqual(self.add(Cut(TALK, 0, 2.1), Cut(TALK, 5.3, 8)), [Cut(TALK, 0, 2.1), Cut(TALK, 5.3, 8)])
        self.words = [*sentence("We open on Monday.", 0), *sentence("We open on Monday.", 5)]
        self.assertEqual(len(self.add(Cut(TALK, 0, 9))), 2)
        self.assertEqual(self.add(Cut(TALK, 4, 9)), [Cut(TALK, 4, 9)])

    def test_mark_over_the_border_of_two_parts_is_in_both(self) -> None:
        found = self.add(Cut(TALK, 0, 2.1), Cut(TALK, 2.1, 4))
        self.assertEqual(
            [(cut.from_, cut.to, bool(cut.note)) for cut in found][1:3], [(1.9, 2.1, True), (2.1, 2.4, True)]
        )

    def test_rest_that_nobody_sees_belongs_to_the_mark(self) -> None:
        self.assertEqual(self.add(Cut(TALK, 1.88, 2.43)), [Cut(TALK, 1.88, 2.43, note="filler: um")])
        self.assertEqual(self.add(Cut(TALK, 2.36, 4)), [Cut(TALK, 2.36, 4)])

    def test_second_search_starts_from_the_same_parts(self) -> None:
        cuts = Cut(TALK, 1.9, 4, note="intro"), Cut(TALK, 4, 8), Cut(TALK, 0, 1)
        marked = self.add(*cuts)
        self.assertEqual(cut_marks.without_marks(marked), list(cuts))
        self.assertEqual(self.add(*marked), marked)
        self.words = []
        self.assertEqual(self.add(*marked), list(cuts))

    def test_parts_of_the_person_stay_separate(self) -> None:
        cuts = [Cut(TALK, 0, 2), Cut(TALK, 2, 4), Cut(TALK, 4, 5, speed=2), Cut(TALK, 5, 6, note="end")]
        self.assertEqual(cut_marks.without_marks(cuts), cuts)
        kept = [Cut(TALK, 0, 2, note="a"), Cut(TALK, 2, 3, note="filler: um"), Cut(TALK, 3, 4, note="b")]
        self.assertEqual(cut_marks.without_marks(kept), [Cut(TALK, 0, 3, note="a"), Cut(TALK, 3, 4, note="b")])
        moved = [Cut(TALK, 0, 2), Cut(TALK, 2.5, 3, note="filler: um"), Cut(TALK, 0, 1)]
        self.assertEqual([cut.note for cut in cut_marks.without_marks(moved)], ["", "", ""])

    def test_note_of_a_person_is_no_mark(self) -> None:
        for note in ("", "filler", "fillers: none", "my filler: um"):
            self.assertEqual(cut_marks.reason_of(Cut(TALK, 0, 1, note=note)), "")
        self.assertEqual(Mark(0, 1, cut_marks.TAKE, "We open").note, "repeated take: We open")


if __name__ == "__main__":
    unittest.main()
