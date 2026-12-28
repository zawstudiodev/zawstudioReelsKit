from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from reelskit.cli.app import main
from reelskit.delivery.profiles import VERTICAL
from reelskit.project import caption_search, review
from reelskit.project.caption_marks import keywords, plain, plain_words, system_emoji
from reelskit.project.caption_wrap import wrap
from reelskit.project.captions import (
    Caption,
    Word,
    export,
    export_ass,
    reading_problems,
    text_problems,
    transcript,
    unmarked,
)
from reelskit.project.subtitles import subrip

MARKED = Caption(0, 2, "It is *free* :fire: today")


class MarksInOtherCommandsTest(unittest.TestCase):
    def test_emoji_characters_are_reported_because_systems_draw_them_differently(self) -> None:
        notes = system_emoji(["Hot \U0001f525 deal", "Hot :fire: deal", "Tick \u2714 done"])
        self.assertEqual(len(notes), 1)
        self.assertIn("caption 1", notes[0])

    def test_wrapping_counts_what_is_seen_and_keeps_both_stars_together(self) -> None:
        shown = "x" * 20 + " :fire: :star: :rocket:"
        self.assertEqual(wrap({"start": 0, "end": 2, "text": shown}, 24), ([{"start": 0, "end": 2, "text": shown}], ""))
        text = "one two three four *five six* seven"
        pages, _ = wrap({"start": 0, "end": 4, "text": text}, 9)
        for page in pages:
            self.assertEqual(page["text"].count("*") % 2, 0, pages)

    def test_search_and_review_show_the_text_without_marks(self) -> None:
        document = {"captions": [{"start": 0, "end": 2, "text": "It is *so free* :fire: today"}]}
        with tempfile.TemporaryDirectory() as folder, contextlib.chdir(folder):
            data = Path("work/projects/t/data")
            data.mkdir(parents=True)
            (data / "captions.json").write_text(json.dumps(document), encoding="utf-8")
            found = caption_search.search(Path("work/projects").resolve(), "is so free today")
            _, parts = review.parts(Path("work/projects/t").resolve(), 2, VERTICAL)
        self.assertEqual([match.text for match in found.matches], ["It is so free today"])
        self.assertEqual([part.text for part in parts], ["It is so free today"])


class PlainTextTest(unittest.TestCase):
    def test_marks_are_removed(self) -> None:
        cases = {
            "It is *free* :fire: today": "It is free today",
            "*two words* here": "two words here",
            "(*new*), *ŻÓŁW*!": "(new), ŻÓŁW!",
            "hot:100:": "hot:100:",
            "Hot :fire:\n:star:\nnow": "Hot\nnow",
        }
        for text, shown in cases.items():
            with self.subTest(text=text):
                self.assertEqual(plain(text), shown)

    def test_signs_that_are_no_marks_stay(self) -> None:
        for text in ("5*3*2", "* a list *", "at 10:30:00", "two  spaces", "a_:b", "rating *****"):
            with self.subTest(text=text):
                self.assertEqual(plain(text), text)

    def test_words_of_a_recording_lose_their_marks(self) -> None:
        words = ["*big", "deal*", ":fire:"]
        self.assertEqual(plain_words("*big deal* :fire:", words), ["big", "deal", ""])
        caption = Caption(0, 2, "*big deal* :fire:", tuple(Word(word, 0.5) for word in words))
        self.assertEqual([word.text for word in unmarked(caption).words], ["big", "deal"])
        self.assertEqual(text_problems([caption]), [])
        self.assertEqual(text_problems([Caption(0, 2, "*big* day", (Word("big", 0), Word("day", 1)))]), [])

    def test_exports_have_no_marks(self) -> None:
        timed = Caption(0, 2, "*free* now", (Word("free", 0), Word("now", 1)))
        outputs = [
            export([MARKED], webvtt=False),
            export([timed], webvtt=True),
            export_ass([MARKED]),
            transcript([MARKED]),
            subrip([MARKED]),
        ]
        for content in outputs:
            with self.subTest(content=content[:20]):
                self.assertNotIn("*free*", content)
                self.assertNotIn(":fire:", content)
                self.assertIn("free", content)
        self.assertIn("free <00:00:01.000>now", outputs[1])

    def test_marks_do_not_count_as_characters_to_read(self) -> None:
        self.assertEqual(reading_problems([Caption(0, 1, "*Twenty* letters ok :fire: :star:")]), [])

    def test_a_caption_of_pictures_only_has_no_text(self) -> None:
        self.assertIn("has no text", text_problems([Caption(0, 1, ":fire:")])[0])


class KeywordsTest(unittest.TestCase):
    def test_numbers_and_names_are_suggested(self) -> None:
        texts = ["We open in Gdańsk.", "The price is 40% lower,", "says Anna from", "NASA and *Bob*"]
        self.assertEqual(keywords(texts), [["Gdańsk"], ["40%"], ["Anna"], ["NASA"]])

    def test_suggestions_do_not_change_the_file(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "data" / "captions.json"
            file.parent.mkdir()
            content = json.dumps({"captions": [{"start": 0, "end": 2, "text": "Only 40 today"}]})
            file.write_text(content, encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(main(["captions", folder, "--suggest-keywords"]), 0)
            self.assertIn("caption 1 (0:00.000): 40", output.getvalue())
            self.assertEqual(file.read_text(encoding="utf-8"), content)


if __name__ == "__main__":
    unittest.main()
