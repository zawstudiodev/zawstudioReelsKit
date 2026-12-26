import contextlib
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from reelskit.project import captions
from reelskit.project.captions import Caption, Word
from reelskit.project.mask import MaskFile, WordMask
from reelskit.project.mask_notes import mask_of, notes
from support import scene, touch

PROJECT = Path("reel")
SPOKEN = [Caption(0, 1, "damn good", (Word("damn", 0, 0.4), Word("good", 0.4, 0.9)))]
FILM = {"duration_s": 4, "size": [1080, 1920], "background": "#000000", "font": "Main.ttf"}


class NotesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.write("mask.json", {"words": ["damn"]})
        captions.save(PROJECT / "data/captions.json", SPOKEN)

    def write(self, name: str, content: Any) -> None:
        touch(PROJECT / "data" / name, json.dumps(content).encode())

    def assert_note(self, *starts: str) -> None:
        found = notes(PROJECT)
        self.assertEqual(len(found), len(starts), found)
        for note, start in zip(found, starts, strict=True):
            self.assertTrue(note.startswith(start), note)

    def test_hidden_words_with_exact_times_need_no_warning(self) -> None:
        self.assertEqual(notes(PROJECT), [])
        self.write("mask.json", {"words": []})
        self.assertEqual(notes(PROJECT), [])

    def test_list_without_captions_hides_nothing(self) -> None:
        (PROJECT / "data/captions.json").unlink()
        self.assert_note("mask.json hides nothing: the film has no captions in captions.json, make them with")

    def test_word_in_no_caption_is_named(self) -> None:
        self.write("mask.json", {"words": ["damn", "Smith", "Leeds"]})
        self.assert_note("mask.json: no caption holds 'Smith', 'Leeds', so nothing was hidden for it.")

    def test_captions_without_an_exact_time_are_counted_once(self) -> None:
        plain = [Caption(number, number + 1, "damn, damn") for number in range(12)]
        captions.save(
            PROJECT / "data/captions.json", [*SPOKEN, *(Caption(c.start + 1, c.end + 1, c.text) for c in plain)]
        )
        self.assert_note("captions.json: masked words without an exact time, so the sound of their whole captions is")
        self.assertTrue(notes(PROJECT)[0].endswith(" Captions: 2, 3, 4, 5, 6, 7, 8, 9, 10, 11 and 2 more"))

    def test_same_word_in_a_scene_of_a_text_film_is_named(self) -> None:
        self.write("film.json", FILM | {"scenes": [scene(text="Good bread"), scene(text="Damn good")]})
        self.assert_note("film.json: scene 2 holds 'damn'. Only captions and the sound are masked")

    def test_same_word_in_a_page_or_a_script_is_named(self) -> None:
        self.write("motion.json", {"page": "reel/film/index.html", "duration": 4})
        for name in ("film/index.html", "film/film.js", "node_modules/a.js", "out/old.html", ".cache/b.js", "notes.md"):
            touch(PROJECT / name, b"<p>damn</p>")
        self.assert_note("film/film.js holds 'damn'", "film/index.html holds 'damn'")

    def test_text_film_uses_its_own_captions(self) -> None:
        captions.save(PROJECT / "data/spoken.json", [Caption(0, 1, "bread")])
        self.write("film.json", FILM | {"scenes": [scene()], "captions": {"file": "reel/data/spoken.json"}})
        self.assert_note("mask.json: no caption holds 'damn'")
        expected = WordMask(MaskFile(("damn",)), Path.cwd() / "reel/data/spoken.json")
        self.assertEqual(mask_of(PROJECT), expected)

    def test_broken_film_is_not_read_without_a_list(self) -> None:
        self.write("motion.json", {"duration": 4})
        (PROJECT / "data/mask.json").unlink()
        self.assertIsNone(mask_of(PROJECT))
        self.assertEqual(notes(PROJECT), [])


if __name__ == "__main__":
    unittest.main()
