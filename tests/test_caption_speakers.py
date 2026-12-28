from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from reelskit.film.captions import with_captions
from reelskit.project import captions
from reelskit.project.caption_formats import parse
from reelskit.project.captions import Caption, Speaker, export
from reelskit.project.speakers import speaker_notes
from reelskit.standards import SPEAKER_COLORS
from support import film_spec

VTT = "WEBVTT\n\n00:00.000 --> 00:01.000\n<v Anna>Where?\n\n00:01.000 --> 00:02.000\n<v.loud Ben>Here &amp; now\n"
TALK = [Caption(0, 1, "Where?", speaker="Anna"), Caption(1, 2, "Here & now", speaker="Ben")]


class ReadingTest(unittest.TestCase):
    def test_voice_tags_name_the_speakers_and_come_back_on_export(self) -> None:
        self.assertEqual(parse(VTT, ".vtt"), (TALK, []))
        written = export(TALK, webvtt=True)
        self.assertIn("<v Anna>Where?", written)
        self.assertEqual(parse(written, ".vtt"), (TALK, []))

    def test_labels_of_two_people_name_the_speakers(self) -> None:
        srt = "1\n00:00:00,000 --> 00:00:01,000\nANNA: Where?\n\n2\n00:00:01,000 --> 00:00:02,000\nBEN: Here.\n"
        found, problems = parse(srt, ".srt")
        self.assertEqual(problems, [])
        self.assertEqual([(item.speaker, item.text) for item in found], [("ANNA", "Where?"), ("BEN", "Here.")])

    def test_one_label_stays_text(self) -> None:
        srt = "1\n00:00:00,000 --> 00:00:01,000\nTIP: Where?\n\n2\n00:00:01,000 --> 00:00:02,000\nAt 10: here\n"
        found, _ = parse(srt, ".srt")
        self.assertEqual([item.text for item in found], ["TIP: Where?", "At 10: here"])

    def test_two_voices_in_one_cue_are_refused(self) -> None:
        _, problems = parse("WEBVTT\n\n00:00.000 --> 00:01.000\n<v A>x</v> <v B>y</v>\n", ".vtt")
        self.assertIn("voices of A and B", problems[0])


class FileTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.file = self.root / "captions.json"

    def test_saving_gives_colors_and_keeps_the_ones_of_the_user(self) -> None:
        captions.save(self.file, TALK)
        content = json.loads(self.file.read_text(encoding="utf-8"))
        self.assertEqual(
            content["speakers"], {"Anna": {"color": SPEAKER_COLORS[0]}, "Ben": {"color": SPEAKER_COLORS[1]}}
        )
        content["speakers"]["Anna"] = {"color": "#112233", "side": "left"}
        self.file.write_text(json.dumps(content), encoding="utf-8")
        captions.save(self.file, TALK)
        self.assertEqual(captions.load_file(self.file).speakers["Anna"], Speaker("#112233", "left"))

    def test_a_file_without_speakers_stays_as_before(self) -> None:
        captions.save(self.file, [Caption(0, 1, "Hi")])
        self.assertEqual(
            json.loads(self.file.read_text(encoding="utf-8")), {"captions": [{"start": 0, "end": 1, "text": "Hi"}]}
        )

    def test_wrong_color_and_side_are_named(self) -> None:
        speakers = {"A": {"color": "red", "side": "top"}}
        self.file.write_text(json.dumps({"captions": [], "speakers": speakers}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "(?s)#RRGGBB.*left or right"):
            captions.load(self.file)

    def test_text_film_draws_color_and_side(self) -> None:
        captions.save(self.file, [*TALK, Caption(2, 3, "Plain")])
        content = json.loads(self.file.read_text(encoding="utf-8"))
        content["speakers"]["Ben"]["side"] = "right"
        self.file.write_text(json.dumps(content), encoding="utf-8")
        spec = film_spec(captions={"file": "captions.json", "color": "#ABCDEF"})
        shown = with_captions(spec, self.root).scenes[-3:]
        self.assertEqual([scene.color for scene in shown], [*SPEAKER_COLORS[:2], "#ABCDEF"])
        self.assertEqual([scene.align for scene in shown], ["center", "right", "center"])


class NotesTest(unittest.TestCase):
    def test_default_colors_can_be_told_apart(self) -> None:
        talk = [Caption(i, i + 1, "x", speaker=str(i)) for i in range(len(SPEAKER_COLORS))]
        self.assertEqual(speaker_notes(talk, {}, "#000000"), [])

    def test_alike_and_unreadable_colors_are_named(self) -> None:
        written = {"Anna": Speaker("#FFFFFF"), "Ben": Speaker("#FAFAFA")}
        notes = speaker_notes(TALK, written, "#EEEEEE")
        self.assertIn("look alike", notes[0])
        self.assertEqual(len(notes), 3)


if __name__ == "__main__":
    unittest.main()
