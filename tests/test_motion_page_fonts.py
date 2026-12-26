import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.motion import page_fonts
from reelskit.motion.page_fonts import MAX_QUOTE, Findings, PageFonts, PageText
from reelskit.motion.spec import MotionSpec
from support import tiny_font, touch

SITE = "http://127.0.0.1:8000"
MAIN = f"{SITE}/work/Main%20font.ttf"
NEXT = f"{SITE}/work/Next.ttf"

type Texts = dict[tuple[str, tuple[str, ...]], str]


class PageFontTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        touch(self.root / "work/Main font.ttf", tiny_font("Zawsze "))
        touch(self.root / "work/Next.ttf", tiny_font("ółwŻ"))

    def check(self, texts: Texts, **faces: tuple[str, ...]) -> Findings:
        page = PageFonts(faces, {PageText(*key): line for key, line in texts.items()})
        return page_fonts.check(page, self.root)


class CheckTests(PageFontTestCase):
    def test_missing_character_is_named_with_its_line(self) -> None:
        found = self.check({("Zawsze", ("Main",)): "Zawsze", ("że", ("Main",)): "Zawsze że"}, main=(MAIN,))
        message = "characters missing in work/Main font.ttf, first in 'Zawsze że', use another font or change the text"
        self.assertEqual(found, Findings([f"{message}: ż (U+017C)"], []))

    def test_browser_takes_a_missing_character_from_the_next_font(self) -> None:
        texts: Texts = {("Zaw Żółw", ("Main", "Next", "sans-serif")): "Zaw Żółw"}
        self.assertEqual(self.check(texts, main=(MAIN,), next=(NEXT,)), Findings([], []))
        self.assertEqual(self.check(texts, main=(MAIN, NEXT)), Findings([], []))
        problems = self.check({("ć", ("Main", "Next")): "ć"}, main=(MAIN,), next=(NEXT,)).problems
        self.assertIn("characters missing in work/Main font.ttf and work/Next.ttf, first in 'ć'", problems[0])

    def test_all_texts_of_a_font_share_one_message(self) -> None:
        texts: Texts = {(char, ("Main",)): f"line {char}" for char in "ąćęż"}
        problems = self.check(texts, main=(MAIN,)).problems
        self.assertEqual(len(problems), 1)
        self.assertIn("first in 'line ą'", problems[0])
        self.assertTrue(problems[0].endswith("ą (U+0105), ć (U+0107), ę (U+0119), ż (U+017C)"))

    def test_first_line_with_the_character_is_named(self) -> None:
        texts: Texts = {("ż", ("Main",)): "first ż", ("że", ("Main",)): "second że"}
        self.assertIn("first in 'first ż'", self.check(texts, main=(MAIN,)).problems[0])

    def test_long_line_is_shortened(self) -> None:
        line = "ż" + "word " * 20
        self.assertIn(
            f"first in '{line[:MAX_QUOTE]}...'", self.check({("ż", ("Main",)): line}, main=(MAIN,)).problems[0]
        )

    def test_font_without_a_file_gives_a_note(self) -> None:
        texts: Texts = {(text, ("Georgia", "serif")): text for text in ("Zawsze", "blisko")}
        note = "the film page names no font file for Georgia, serif, so its characters were not checked"
        self.assertEqual(self.check(texts, main=(MAIN,)), Findings([], [note]))

    def test_font_that_cannot_be_read_gives_a_note(self) -> None:
        touch(self.root / "work/web.woff2", b"wOF2 and more")
        for address, reason in (
            (f"{SITE}/work/None.ttf", "work/None.ttf cannot be opened: "),
            (f"{SITE}/work/web.woff2", "work/web.woff2 "),
            ("https://example.com/font.ttf", "https://example.com/font.ttf is on another server"),
            ("data:font/ttf;base64,AAAA", "a font is written into the page"),
        ):
            with self.subTest(address):
                problems, notes = self.check({("ż", ("Main",)): "ż"}, main=(address,))
                self.assertEqual((problems, len(notes)), ([], 1))
                self.assertTrue(notes[0].startswith(reason), notes)
                self.assertTrue(notes[0].endswith(", so its characters were not checked"), notes)

    def test_letters_from_parts_give_a_note(self) -> None:
        touch(self.root / "work/Parts.ttf", tiny_font("z\u0307"))
        problems, notes = self.check({("ż", ("Parts",)): "ż"}, parts=(f"{SITE}/work/Parts.ttf",))
        self.assertEqual(problems, [])
        self.assertIn("work/Parts.ttf puts letters together from parts: ż (U+017C)", notes[0])


class LookTests(unittest.TestCase):
    def test_whole_film_is_read_and_each_text_is_kept_once(self) -> None:
        def page(time: float, _: str) -> dict[str, Any]:
            texts = {"Early": "Early line"} if time < 1 else {"Late": "Late line", "Early": "Other line"}
            faces = {"main": [MAIN]} if time < 1 else {"main": [MAIN, NEXT]}
            return {"faces": faces, "written": [{"families": ["Main", "serif"], "texts": texts}]}

        camera = mock.Mock()
        camera.ask.side_effect = page
        found = page_fonts.look(MotionSpec("page.html", 1.2), camera)
        self.assertEqual([call.args[0] for call in camera.ask.call_args_list], [0, 0.5, 1])
        self.assertEqual(found.faces, {"main": (MAIN, NEXT)})
        families = ("Main", "serif")
        expected = {PageText("Early", families): "Early line", PageText("Late", families): "Late line"}
        self.assertEqual(found.texts, expected)
