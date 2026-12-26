import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.film.spec import FilmSpec
from reelskit.motion.page_fonts import Findings, PageFonts, PageText
from reelskit.motion.spec import MotionSpec
from reelskit.project import font_check
from support import FONT, film_spec, scene, tiny_font, touch

OTHER = "fonts/Other.ttf"


class TextFilmTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        touch(self.root / FONT, tiny_font("Zawsze "))
        touch(self.root / OTHER, tiny_font("blisko"))

    def check(self, *scenes: dict[str, Any], **changes: Any) -> Findings:
        return font_check.check_text_film(film_spec(scenes=list(scenes), **changes), self.root)

    def captions(self, *texts: str) -> str:
        items = [{"start": index, "end": index + 1, "text": text} for index, text in enumerate(texts)]
        touch(self.root / "captions.json", json.dumps({"captions": items}).encode())
        return "captions.json"

    def test_good_film_has_no_findings(self) -> None:
        captions = {"file": self.captions("blisko"), "font": OTHER}
        found = self.check(scene(text="Zawsze"), scene(text="blisko", font=OTHER), captions=captions)
        self.assertEqual(found, Findings([], []))

    def test_missing_characters_name_the_scene_and_the_font(self) -> None:
        found = self.check(scene(text="Zawsze"), scene(text="że"), scene(text="blisk\u0105", font=OTHER))
        self.assertEqual(len(found.problems), 2)
        self.assertRegex(found.problems[0], rf"^scene 2: characters missing in {FONT}, .*: ż \(U\+017C\)$")
        self.assertRegex(found.problems[1], rf"^scene 3: characters missing in {OTHER}, .*: ą \(U\+0105\)$")

    def test_captions_are_checked_with_their_own_font(self) -> None:
        for changes, name in (({}, FONT), ({"font": OTHER}, OTHER)):
            found = self.check(scene(text="Zawsze"), captions={"file": self.captions("ł"), **changes})
            with self.subTest(name):
                self.assertEqual(len(found.problems), 1)
                self.assertRegex(found.problems[0], rf"^captions: .*missing in {name}.*ł \(U\+0142\)$")

    def test_missing_file_is_named_once(self) -> None:
        captions = {"file": self.captions("ł")}
        found = self.check(scene(text="A"), scene(text="B"), font="fonts/None.ttf", captions=captions)
        self.assertEqual(found.problems, ["missing font file: fonts/None.ttf (put it in work/assets/fonts)"])

    def test_font_that_cannot_be_read_gives_a_note(self) -> None:
        touch(self.root / FONT, b"not a font")
        problems, notes = self.check(scene(text="Zawsze"), captions={"file": self.captions("ł")})
        self.assertEqual((problems, len(notes)), ([], 1))
        self.assertIn(FONT, notes[0])

    def test_one_note_names_all_letters_from_parts(self) -> None:
        touch(self.root / FONT, tiny_font("zc\u0307\u0301"))
        problems, notes = self.check(scene(text="ż"), scene(text="ć"), captions={"file": self.captions("ź")})
        self.assertEqual((problems, len(notes)), ([], 1))
        self.assertIn(f"{FONT} puts letters together from parts: ż (U+017C), ć (U+0107), ź (U+017A)", notes[0])

    def test_composition_is_not_checked(self) -> None:
        spec = FilmSpec.from_dict({"duration_s": 4, "composition": "film"})
        note = "the fonts of a composition are in its HTML file, so they were not checked"
        self.assertEqual(font_check.check_text_film(spec, self.root), Findings([], [note]))


class AnimatedFilmTests(unittest.TestCase):
    def test_texts_of_the_page_are_compared_with_its_font_files(self) -> None:
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        touch(root / FONT, tiny_font("A"))
        page = PageFonts({"main": (f"http://127.0.0.1:8000/{FONT}",)}, {PageText("Ż", ("Main",)): "Ż"})
        spec = MotionSpec("page.html", 1)
        with mock.patch.object(font_check, "survey", return_value=page) as survey:
            found = font_check.check_animated_film(spec, root)
        self.assertEqual(survey.call_args.args[:2], (spec, root))
        self.assertIn("Ż (U+017B)", found.problems[0])
