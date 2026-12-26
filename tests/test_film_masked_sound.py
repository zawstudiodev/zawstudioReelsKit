import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelskit.film.masked_sound import save_without_words, without_words
from reelskit.film.soundtrack import Track
from reelskit.project import captions
from reelskit.project.captions import Caption, Word
from reelskit.project.mask import MaskFile, WordMask
from reelskit.sound.loudness import Loudness
from reelskit.standards import MASK_MAX_GAIN_DB, MAX_LUFS
from support import touch


class MaskedSoundTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.sound = touch(self.folder / "score.wav", b"whole")
        words = (Word("damn", 0.5, 0.8), Word("good", 0.8, 1))
        captions.save(self.folder / "captions.json", [Caption(0, 1, "damn good", words)])
        module = "reelskit.film.masked_sound"
        self.mix = self.enterContext(mock.patch(f"{module}.mix", return_value=Track(self.folder / "rest.wav", "gain")))
        self.save = self.enterContext(mock.patch(f"{module}.save_sound"))
        self.save.side_effect = lambda arguments, out: touch(out, " ".join(arguments).encode())
        self.analyse = self.enterContext(mock.patch(f"{module}.analyse", side_effect=self.loudness))
        self.left, self.lost = -17.0, 0.0

    def loudness(self, file: Path, *filters: str) -> Loudness:
        return Loudness(self.left - ("sin(" in ",".join(filters)) * self.lost, -3, 5, -30, 0)

    def words(self, entry: str = "damn") -> WordMask:
        return WordMask(MaskFile((entry,)), self.folder / "captions.json")

    def test_words_leave_the_finished_sound_and_the_rest_keeps_the_loudness(self) -> None:
        track, words = Track(self.sound, "volume=2"), self.words()
        without_words(track, words, 4, -14, self.folder)
        [rest], duration, lufs, out = self.mix.call_args.args
        self.assertEqual((rest.file, duration, lufs), (self.sound, 4, -14))
        self.assertEqual(rest.filters, f"volume=2,{words.sound_filter()}")
        self.assertNotIn("sin(", rest.filters)
        self.assertNotEqual(out, self.sound)

    def test_tone_comes_after_the_gain_that_would_raise_it(self) -> None:
        words = self.words()
        found = without_words(Track(self.sound, "volume=2"), words, 4, -14, self.folder)
        self.assertEqual(found, Track(self.folder / "rest.wav", f"gain,{words.sound_filter(-14)}"))
        self.assertIn("sin(", found.filters)

    def test_rest_makes_up_for_the_tone_that_is_quieter(self) -> None:
        words, self.lost = self.words(), 0.75
        for target, aim in ((-14, -13.25), (-5.25, MAX_LUFS)):
            with self.subTest(target=target):
                without_words(Track(self.sound, "volume=2"), words, 4, target, self.folder)
                self.assertEqual(self.mix.call_args.args[2], aim)
                self.analyse.assert_called_with(self.sound, "volume=2", words.sound_filter(-17))

    def test_noise_that_is_left_alone_is_not_raised(self) -> None:
        track, words = Track(self.sound, "volume=2"), self.words()
        for left, is_raised in ((-14 - MASK_MAX_GAIN_DB, True), (-27, False), (-60, False), (-math.inf, False)):
            with self.subTest(left=left):
                self.mix.reset_mock()
                self.left = left
                found = without_words(track, words, 4, -14, self.folder)
                self.assertEqual(self.mix.called, is_raised)
                if not is_raised:
                    self.assertEqual(found, Track(self.sound, f"volume=2,{words.sound_filter(-14)}"))

    def test_film_without_a_hidden_word_keeps_its_sound(self) -> None:
        track = Track(self.sound, "volume=2")
        for words in (None, self.words("Leeds")):
            with self.subTest(words=words):
                self.assertIs(without_words(track, words, 4, -14, self.folder), track)
                save_without_words(self.sound, words, 4)
                self.assertEqual(self.sound.read_bytes(), b"whole")
        self.mix.assert_not_called()

    def test_saved_sound_is_replaced_and_keeps_its_own_loudness(self) -> None:
        words = self.words()
        save_without_words(self.sound, words, 4)
        self.assertEqual(self.mix.call_args.args[2], -17)
        filters = f"gain,{words.sound_filter(-17)}"
        self.assertEqual(self.sound.read_text(), f"-i {self.folder / 'rest.wav'} -af {filters}")
        self.assertEqual(sorted(file.name for file in self.folder.iterdir()), ["captions.json", "score.wav"])

    def test_silent_sound_has_nothing_to_hide(self) -> None:
        self.left = -math.inf
        save_without_words(self.sound, self.words(), 4)
        self.assertEqual(self.sound.read_bytes(), b"whole")


if __name__ == "__main__":
    unittest.main()
