import unittest
from collections.abc import Sequence

from reelskit.sound.voice_words import Sound, follow, letters, script_words
from reelskit.sound.words import SpokenWord

DASH = "\N{EN DASH}"
STRESS = "\N{MODIFIER LETTER VERTICAL LINE}"


def sounds(signs: str, start: float = 0.0) -> list[Sound]:
    """Give every sign a tenth of a second."""
    return [Sound(sign, start + index / 10, start + (index + 1) / 10) for index, sign in enumerate(signs)]


class ScriptWordsTests(unittest.TestCase):
    def test_lone_mark_stays_with_the_word_before_it(self) -> None:
        self.assertEqual(script_words(f"Two ways  {DASH} one\nresult !"), ["Two", f"ways {DASH}", "one", "result !"])
        self.assertEqual(script_words(f"90% {DASH} 5 zł."), [f"90% {DASH}", "5", "zł."])
        self.assertEqual(script_words(" "), [])


class LettersTests(unittest.TestCase):
    def test_time_of_a_word_is_divided_between_its_letters(self) -> None:
        found = letters([SpokenWord("Żur,", 1.0, 1.6), SpokenWord(DASH, 1.6, 1.7)])
        self.assertEqual([sound.sign for sound in found], ["ż", "u", "r"])
        for sound, start in zip(found, (1.0, 1.2, 1.4), strict=True):
            self.assertAlmostEqual(sound.start, start)
            self.assertAlmostEqual(sound.end, start + 0.2)


class FollowTests(unittest.TestCase):
    def times(self, words: Sequence[str], spelled: Sequence[str], heard: Sequence[Sound]) -> list[tuple[float, float]]:
        found = follow(words, spelled, heard)
        self.assertEqual([word.text for word in found], list(words))
        return [(round(word.start, 3), round(word.end, 3)) for word in found]

    def test_words_get_the_time_of_their_sounds(self) -> None:
        times = self.times(["Two", "ways."], [f"t{STRESS}uu", f"w{STRESS}eiz"], sounds(f"t{STRESS}uu w{STRESS}eiz."))
        self.assertEqual(times, [(0.0, 0.4), (0.5, 1.0)])

    def test_number_that_is_read_as_words_keeps_its_figures(self) -> None:
        self.assertEqual(
            self.times(["Only", "90%", "left"], ["only", "ninety percent", "left"], sounds("only ninety percent left")),
            [(0.0, 0.4), (0.5, 1.9), (2.0, 2.4)],
        )

    def test_words_that_were_not_heard_share_the_time_between_their_neighbors(self) -> None:
        heard = [*sounds("abc"), *sounds("xyz", 1.3)]
        self.assertEqual(
            self.times(["abc", "?1", "?2", "xyz"], ["abc", "qq", "ww", "xyz"], heard),
            [(0.0, 0.3), (0.3, 0.8), (0.8, 1.3), (1.3, 1.6)],
        )

    def test_unknown_words_at_the_borders_are_as_short_as_possible(self) -> None:
        times = self.times(["q", "abc", "w"], ["q", "abc", "w"], sounds("abc"))
        self.assertEqual(times, [(0.0, 0.01), (0.01, 0.3), (0.3, 0.31)])

    def test_silence_has_no_words(self) -> None:
        self.assertEqual(follow(["a"], ["a"], []), [])


if __name__ == "__main__":
    unittest.main()
