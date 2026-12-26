import json
import tempfile
import unittest
from pathlib import Path

from reelskit.project import transcript
from reelskit.sound.words import SpokenWord
from support import touch


class TranscriptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_word_without_an_end_lasts_until_the_next_one(self) -> None:
        words = [{"text": "Um,", "start": 1}, {"text": "hi", "start": 1.5, "end": 1.7}, {"text": "there", "start": 2}]
        captions = [
            {"start": 1, "end": 3, "text": "Um, hi there", "words": words},
            {"start": 3, "end": 4, "text": "Bye", "words": [{"text": "Bye", "start": 3}]},
        ]
        file = touch(self.folder / "talk.captions.json", json.dumps({"captions": captions}).encode())
        found = [("Um,", 1, 1.5), ("hi", 1.5, 1.7), ("there", 2, 3), ("Bye", 3, 4)]
        self.assertEqual(transcript.load(file), [SpokenWord(*word) for word in found])

    def test_webvtt_with_word_times(self) -> None:
        cue = b"WEBVTT\n\n00:01.000 --> 00:02.000\nUm <00:01.500>hello\n"
        self.assertEqual([word.start for word in transcript.load(touch(self.folder / "talk.vtt", cue))], [1, 1.5])

    def test_captions_without_word_times_are_refused(self) -> None:
        file = touch(self.folder / "talk.srt", b"1\n00:00:01,000 --> 00:00:02,000\nUm hello\n")
        with self.assertRaisesRegex(ValueError, r"^talk\.srt: caption 1 has no word times"):
            transcript.load(file)


if __name__ == "__main__":
    unittest.main()
