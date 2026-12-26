import unittest

from reelskit import standards
from reelskit.sound import takes
from reelskit.sound.words import SpokenWord


def said(*phrases: str, pause: float = 1.0) -> list[SpokenWord]:
    """Say every phrase with three words in a second and a pause after it."""
    words: list[SpokenWord] = []
    second = 0.0
    for phrase in phrases:
        for text in phrase.split():
            words.append(SpokenWord(text, second, second + 1 / 3))
            second += 1 / 3
        second += pause
    return words


class TakeTests(unittest.TestCase):
    def found(self, *phrases: str, pause: float = 1.0) -> list[str]:
        words = said(*phrases, pause=pause)
        return [" ".join(words[number].text for number in take) for take in takes.find(words)]

    def test_all_attempts_except_the_last_one_are_found(self) -> None:
        phrases = "Hello there.", "We open on", "We open on Monday at", "We open on Monday at nine.", "Come and try it."
        self.assertEqual(self.found(*phrases), ["We open on", "We open on Monday at"])

    def test_a_mark_without_a_pause_ends_an_attempt(self) -> None:
        self.assertEqual(self.found("We open on, we open on Monday"), ["We open on,"])
        self.assertEqual(self.found("we open on we open on Monday"), [])

    def test_several_sentences_in_one_attempt(self) -> None:
        text = "Our bread is fresh.", "Come and try it."
        self.assertEqual(self.found(*text, *text, "Bye."), [" ".join(text)])

    def test_person_who_breaks_off_in_a_word(self) -> None:
        self.assertEqual(self.found("We open on Mon-", "We open on Monday"), ["We open on Mon-"])
        self.assertEqual(self.found("We open on Friday", "We open on Monday"), [])

    def test_wrong_last_word_after_many_equal_ones(self) -> None:
        attempt = "The bakery opens again on Moon"
        self.assertEqual(self.found(attempt, "The bakery opens again on Monday morning"), [attempt])

    def test_small_difference_in_a_long_sentence(self) -> None:
        attempt = "Every morning we bake the bread in our old oven for you"
        self.assertEqual(self.found(attempt, attempt.replace("the bread", "bread")), [])
        self.assertEqual(self.found(attempt, attempt.replace("old", "own")), [attempt])
        self.assertEqual(self.found(attempt, "Every evening we sell the rolls in our new shop for you"), [])

    def test_lists_and_short_words_are_no_attempts(self) -> None:
        self.assertEqual(self.found("We have bread.", "We have rolls.", "We have cakes."), [])
        self.assertEqual(self.found("Very good.", "Very good."), [])
        self.assertEqual(takes.find([]), [])

    def test_later_repetition_belongs_to_the_text(self) -> None:
        sentence = "Come and try it."
        near = standards.MAX_TAKE_GAP_S
        self.assertEqual(self.found(sentence, sentence, pause=near - 0.1), [sentence])
        self.assertEqual(self.found(sentence, sentence, pause=near + 0.1), [])

    def test_very_long_attempt_is_not_compared(self) -> None:
        phrases = [f"Word{number} is the next one." for number in range(30)]
        self.assertEqual(len(self.found(*phrases[:15], *phrases[:15])), 1)
        self.assertEqual(self.found(*phrases, *phrases), [])

    def test_limits(self) -> None:
        self.assertEqual((standards.MAX_TAKE_GAP_S, standards.MAX_TAKE_S), (15, 60))
        self.assertEqual((standards.MIN_TAKE_WORDS, standards.SAME_TAKE_SHARE), (3, 0.9))
        self.assertEqual(standards.PHRASE_PAUSE_S, 0.3)


if __name__ == "__main__":
    unittest.main()
