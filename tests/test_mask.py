import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.project import captions, mask
from reelskit.project.captions import Caption, Word
from reelskit.project.mask import MaskFile, Moment, WordMask
from reelskit.schema import SpecError
from support import touch

SPOKEN = Caption(
    1, 3, "We sell\ndamn good", (Word("We", 1), Word("sell", 1.2, 1.5), Word("damn", 1.6), Word("good", 2))
)
PLAIN = Caption(3, 4, "Damn, says Smith")


class ApplyTests(unittest.TestCase):
    def test_words_are_hidden_in_the_text_and_in_its_words(self) -> None:
        found = mask.apply(MaskFile(("damn", "Leeds")), [SPOKEN, Caption(4, 5, "Bye")])
        words = (Word("We", 1), Word("sell", 1.2, 1.5), Word("****", 1.6), Word("good", 2))
        self.assertEqual(found.captions, (Caption(1, 3, "We sell\n**** good", words), Caption(4, 5, "Bye")))
        self.assertEqual(found.moments, (Moment(1, 1.6, 2, "damn", "****", exact=True),))
        self.assertEqual(found.unused, ("Leeds",))
        self.assertEqual(captions.text_problems(list(found.captions)), [])

    def test_time_goes_from_the_first_word_to_the_end_of_the_last_one(self) -> None:
        for entry, start, end in (
            ("sell", 1.2, 1.5),
            ("we sell", 1, 1.5),
            ("sell damn", 1.2, 2),
            ("damn", 1.6, 2),
            ("good", 2, 3),
        ):
            with self.subTest(entry):
                [moment] = mask.apply(MaskFile((entry,)), [SPOKEN]).moments
                self.assertEqual((moment.start, moment.end, moment.exact), (start, end, True))

    def test_word_without_any_length_lasts_until_a_later_one_starts(self) -> None:
        for damn, good, end in (
            (Word("damn", 1), Word("good", 1), 1.4),
            (Word("damn", 1, 1), Word("good", 1.2), 1.2),
            (Word("damn", 1, 1), Word("good", 1, 1.4), 1.4),
        ):
            with self.subTest(damn=damn, good=good):
                caption = Caption(0, 2, "damn good bread", (damn, good, Word("bread", 1.4)))
                [moment] = mask.apply(MaskFile(("damn",)), [caption]).moments
                self.assertEqual((moment.start, moment.end), (1, end))

    def test_part_of_a_word_takes_the_time_of_the_whole_word(self) -> None:
        caption = Caption(0, 2, "Ask Smith-Jones", (Word("Ask", 0), Word("Smith-Jones", 0.5, 1.5)))
        found = mask.apply(MaskFile(("jones",)), [caption])
        self.assertEqual(found.captions[0].words[1], Word("Smith-*****", 0.5, 1.5))
        self.assertEqual(found.moments, (Moment(1, 0.5, 1.5, "Jones", "*****", exact=True),))

    def test_caption_without_word_times_gives_its_whole_time(self) -> None:
        wrong = Caption(5, 6, "damn bread", (Word("damn", 5),))
        found = mask.apply(MaskFile(("damn", "smith"), "first-letter"), [PLAIN, wrong])
        self.assertEqual([item.text for item in found.captions], ["D***, says S****", "d*** bread"])
        self.assertEqual(
            [(m.caption, m.start, m.end, m.exact) for m in found.moments], [(1, 3, 4, False)] * 2 + [(2, 5, 6, False)]
        )
        self.assertEqual(found.captions[1].words, ())

    def test_accents_saved_as_two_characters_keep_their_words(self) -> None:
        caption = Caption(0, 1, "cafe\u0301 damn", (Word("cafe\u0301", 0), Word("damn", 0.5)))
        [shown] = mask.apply(MaskFile(("damn",)), [caption]).captions
        self.assertEqual([word.text for word in shown.words], ["café", "****"])


class LoadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.film = self.data / "film.json"

    def write(self, content: Any) -> None:
        touch(self.data / mask.FILE_NAME, json.dumps(content).encode())

    def test_missing_and_empty_lists_hide_nothing(self) -> None:
        self.assertIsNone(mask.load(self.film))
        self.write({"words": []})
        self.assertIsNone(mask.load(self.film))
        self.assertEqual(mask.shown(None, [PLAIN]), [PLAIN])

    def test_list_belongs_to_the_captions_of_the_film(self) -> None:
        self.write({"words": ["damn"], "style": "first-letter", "sound": "mute"})
        rules = MaskFile(("damn",), "first-letter", "mute")
        self.assertEqual(mask.load(self.film), WordMask(rules, self.data / "captions.json"))
        self.assertEqual(mask.load(self.film, Path("spoken.json")), WordMask(rules, Path("spoken.json")))

    def test_example_of_the_messages_is_a_correct_list(self) -> None:
        self.write(json.loads(mask.EXAMPLE))
        self.assertEqual(mask.load(self.film), WordMask(MaskFile(("damn", "Smith")), self.data / "captions.json"))

    def test_every_mistake_is_explained(self) -> None:
        for content, message in (
            ({}, "missing fields: words"),
            ({"words": "damn"}, "words must be a list"),
            ({"words": ["damn", "***"]}, r"every word needs a letter or a digit, not '\*\*\*'"),
            ({"words": ["damn"], "style": "blur"}, "style must be stars or first-letter, not 'blur'"),
            ({"words": ["damn"], "sound": "beep"}, "sound must be bleep or mute, not 'beep'"),
            ({"words": ["damn"], "sounds": "mute"}, "unknown field sounds, did you mean sound"),
        ):
            with self.subTest(content=content), self.assertRaisesRegex(SpecError, rf"^mask\.json: {message}"):
                self.write(content)
                mask.load(self.film)


class WordMaskTests(unittest.TestCase):
    def setUp(self) -> None:
        self.file = Path(self.enterContext(tempfile.TemporaryDirectory())) / "captions.json"

    def words(self, sound: str = "bleep", entry: str = "damn") -> WordMask:
        return WordMask(MaskFile((entry,), sound=sound), self.file)

    def test_the_source_text_stays_untouched(self) -> None:
        captions.save(self.file, [SPOKEN])
        before = self.file.read_bytes()
        self.assertEqual(self.words().read().captions[0].text, "We sell\n**** good")
        self.assertEqual(self.file.read_bytes(), before)

    def test_sound_gets_the_moments_and_a_tone_only_when_it_is_wanted(self) -> None:
        captions.save(self.file, [SPOKEN])
        for sound, level in (("bleep", 0.1), ("mute", 0)):
            with self.subTest(sound), mock.patch("reelskit.project.mask.without") as without:
                self.words(sound).sound_filter(-14)
                self.assertEqual(list(without.call_args.args[0]), [(1.6, 2)])
                self.assertAlmostEqual(without.call_args.args[1], level)

    def test_sound_stays_when_no_caption_holds_a_word(self) -> None:
        self.assertEqual(self.words().sound_filter(-14), "")
        captions.save(self.file, [SPOKEN])
        self.assertEqual(self.words(entry="Leeds").sound_filter(-14), "")

    def test_wrong_times_are_problems_because_the_word_would_be_heard(self) -> None:
        self.assertEqual(self.words().problems(5), [])
        captions.save(self.file, [SPOKEN])
        self.assertEqual(self.words().problems(5), [])
        self.assertEqual(self.words().problems(), [])
        [problem] = self.words().problems(2)
        self.assertRegex(problem, r"^captions\.json: ")
        touch(self.file, b'{"captions": [{"start": 1}]}')
        self.assertRegex(self.words().problems()[0], r"^captions\.json: ")


if __name__ == "__main__":
    unittest.main()
