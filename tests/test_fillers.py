import unittest

from reelskit.sound import fillers
from reelskit.sound.words import SpokenWord


def said(text: str) -> list[SpokenWord]:
    return [SpokenWord(word, second, second + 0.5) for second, word in enumerate(text.split())]


class FillerTests(unittest.TestCase):
    def heard(self, text: str, *words: str) -> list[str]:
        spoken = said(text)
        return [" ".join(spoken[number].text for number in place) for place in fillers.find(spoken, words)]

    def test_marks_capitals_and_longer_sounds_do_not_matter(self) -> None:
        text = "UMMM, the U.M. uh-huh uhh... bread, Hmm hum um"
        self.assertEqual(self.heard(text, *fillers.WORDS["en"]), ["UMMM,", "U.M.", "uhh...", "Hmm", "um"])

    def test_polish_words_are_not_fillers(self) -> None:
        text = "Yyy, my i wy, eee... ten chleb a, hmm jest"
        self.assertEqual(self.heard(text, *fillers.WORDS["pl"]), ["Yyy,", "eee...", "hmm"])
        self.assertEqual(self.heard("a the I ha ahead her erase", *fillers.WORDS["en"]), [])

    def test_fillers_of_several_words_win_over_shorter_ones(self) -> None:
        self.assertEqual(self.heard("You know, we like, you see you", "you", "you know"), ["You know,", "you", "you"])
        self.assertEqual(self.heard("we are like", "like you"), [])
        self.assertEqual(self.heard("no wie\u0328c, tak", "no wi\u0119c"), ["no wie\u0328c,"])

    def test_nothing_to_find(self) -> None:
        self.assertEqual(self.heard("um", *()), [])
        self.assertEqual(self.heard("", "um"), [])
        self.assertEqual(self.heard("... - um", "um"), ["um"])

    def test_text_for_a_speech_model(self) -> None:
        self.assertEqual(fillers.as_text(("um", "you know")), "Um, you know.")
        self.assertEqual(fillers.as_text(()), "")


if __name__ == "__main__":
    unittest.main()
