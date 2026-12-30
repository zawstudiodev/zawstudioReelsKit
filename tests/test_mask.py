import json
import shutil
import tempfile
import unittest
from pathlib import Path

from reelskit.cli.codes import identify
from reelskit.delivery.runner import run_ffmpeg
from reelskit.project import captions, mask
from reelskit.project.captions import Caption, Word
from reelskit.schema import SpecError

WORDS = (Word("Call", 0.0, 0.4), Word("Anna", 0.5, 0.9), Word("today.", 1.0, 1.5))
CAPTION = Caption(0.0, 1.5, "Call Anna today.", WORDS)
MASK = mask.Mask((("anna",),))


class MaskTests(unittest.TestCase):
    def test_text_and_words_are_hidden_and_the_source_stays(self) -> None:
        shown = mask.apply(CAPTION, MASK)
        self.assertEqual((shown.text, shown.words[1].text), ("Call **** today.", "****"))
        self.assertEqual(CAPTION.text, "Call Anna today.")
        self.assertEqual(mask.hidden("Anna, Annabel", mask.Mask(MASK.phrases, "first-letter")), "A***, Annabel")

    def test_phone_number_is_a_phrase(self) -> None:
        self.assertEqual(mask.hidden("Ring 600-100 now", mask.Mask((("600", "100"),))), "Ring ***-*** now")

    def test_moment_takes_the_word_times(self) -> None:
        [moment] = mask.moments([CAPTION], MASK)
        self.assertEqual(moment, mask.Moment(0.5, 0.9, "anna", True))

    def test_word_without_exact_time_covers_more_and_is_reported(self) -> None:
        open_ended = Caption(0.0, 1.5, "Call Anna today.", (WORDS[0], Word("Anna", 0.5, None), WORDS[2]))
        for caption, span in ((open_ended, (0.5, 1.0)), (Caption(0.0, 1.5, "Call Anna today."), (0.0, 1.5))):
            found = tuple(mask.moments([caption], MASK))
            self.assertEqual((found[0].start, found[0].end, found[0].exact), (*span, False))
            self.assertEqual(identify(mask.notes(mask.Mask(MASK.phrases, moments=found), [])[0])[0], "mask.inexact")

    def test_missing_word_and_scene_text_are_reported(self) -> None:
        notes = mask.notes(MASK, ["Meet Anna"])
        self.assertEqual([identify(note)[0] for note in notes], ["mask.not_found", "mask.scene_text"])

    def test_file_is_checked_and_captions_are_read_masked(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder)
            file = data / "captions.json"
            captions.save(file, [CAPTION])
            before = file.read_bytes()
            (data / "mask.json").write_text('{"words": ["Anna"], "sound": "beep"}', encoding="utf-8")
            with self.assertRaises(SpecError):
                mask.load(data)
            (data / "mask.json").write_text(json.dumps({"words": ["Anna"]}), encoding="utf-8")
            self.assertEqual(mask.captions_of(file, data)[0].text, "Call **** today.")
            loaded = mask.load(data, file)
            assert loaded
            self.assertEqual(len(loaded.moments), 1)
            self.assertEqual(file.read_bytes(), before)


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class MaskFfmpegTests(unittest.TestCase):
    def levels(self, sound: str, tone: int) -> list[float]:
        rules = mask.Mask(MASK.phrases, sound=sound, moments=(mask.Moment(1.0, 2.0, "anna", True),))
        raw = run_ffmpeg(
            *("-f", "lavfi", "-i", f"sine=frequency={tone}:duration=3", "-af", mask.sound_filters(rules)),
            *("-ac", "1", "-ar", "8000", "-f", "s16le", "-"),
        )
        samples = memoryview(raw).cast("h")
        return [max(map(abs, samples[int(at * 8000) : int((at + 0.5) * 8000)])) for at in (0.2, 1.2, 2.3)]

    def test_word_is_silent(self) -> None:
        before, during, after = self.levels("mute", 440)
        self.assertEqual(during, 0)
        self.assertGreater(min(before, after), 1000)

    def test_bleep_replaces_the_word(self) -> None:
        self.assertGreater(self.levels("bleep", 440)[1], 3000)


if __name__ == "__main__":
    unittest.main()
