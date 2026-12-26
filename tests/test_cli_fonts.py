import contextlib
import io
import json
import struct
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.cli.app import main
from reelskit.motion.page_fonts import Findings
from reelskit.project import open_fonts, workspace
from reelskit.project.alphabets import LANGUAGES, POLISH, letters
from stand_in_server import StandInServer, stand_in
from support import scene, tiny_font, touch

PROJECT = workspace.PROJECTS / "reel"
FONT = "work/assets/fonts/testsans/TestSans.ttf"
METADATA = """
name: "Test Sans"
designer: "Ada Nowak"
fonts {
  style: "normal"
  filename: "TestSans.ttf"
}
"""
WEIGHTS = struct.pack(">8H4s3l2H", 1, 0, 16, 2, 1, 20, 0, 0, b"wght", 100 << 16, 100 << 16, 900 << 16, 0, 0)


class FontCommandTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))

    def run_command(self, *arguments: str) -> tuple[int, str, str]:
        with (
            contextlib.redirect_stdout(io.StringIO()) as output,
            contextlib.redirect_stderr(io.StringIO()) as errors,
        ):
            code = main(["fonts", *arguments])
        return code, output.getvalue(), errors.getvalue()

    def answer(self, *arguments: str) -> dict[str, Any]:
        answer: dict[str, Any] = json.loads(self.run_command(*arguments, "--json")[1])
        return answer


class AddCommandTests(FontCommandTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.server: StandInServer = self.enterContext(stand_in())
        self.enterContext(mock.patch.object(open_fonts, "SITE", self.server.address))
        self.offer(tiny_font(letters(POLISH)))

    def offer(self, font: bytes) -> None:
        folder = "/ofl/testsans"
        files = {"METADATA.pb": METADATA.encode(), "OFL.txt": b"license", "TestSans.ttf": font}
        self.server.answers = {f"{folder}/{name}": content for name, content in files.items()}

    def test_font_is_ready_to_use_and_its_languages_are_named(self) -> None:
        code, output, errors = self.run_command("add", "Test Sans")
        self.assertEqual((code, errors), (0, ""))
        for line in (
            f"[OK] font saved: {FONT}",
            "[OK] license saved: work/assets/fonts/testsans/OFL.txt",
            "[OK] font source: Test Sans by Ada Nowak, SIL Open Font License 1.1, from https://github.com/google/fonts/"
            "tree/main/ofl/testsans",
            "[OK] Polish letters: TestSans.ttf has all of them",
            "All letters: English, Polish",
        ):
            self.assertIn(f"{line}\n", output)
        self.assertIn("Letters are missing: Bulgarian, Croatian, ", output)

    def test_manifest_with_the_new_font_is_valid(self) -> None:
        self.run_command("add", "Test Sans")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["assets", "verify"]), 0)

    def test_json_has_the_entry_the_files_and_the_languages(self) -> None:
        answer = self.answer("add", "Test Sans")
        self.assertTrue(answer["ok"])
        codes = [message["code"] for message in answer["messages"]]
        self.assertEqual(codes, ["font.saved", "font.license_saved", "font.source", "font.letters"])
        files = [FONT, "work/assets/fonts/testsans/OFL.txt", "work/assets/manifest.json"]
        self.assertEqual([Path(name) for name in answer["files"]], [Path(name) for name in files])
        data = answer["data"]
        self.assertEqual((data["family"], data["languages"]), ("Test Sans", ["English", "Polish"]))
        self.assertEqual(sorted(data["languages"] + data["incomplete_languages"]), sorted(LANGUAGES))
        self.assertEqual(data["fonts"][0]["path"], "fonts/testsans/TestSans.ttf")

    def test_missing_polish_letters_are_listed(self) -> None:
        self.offer(tiny_font(letters("English") + "óÓ"))
        code, _, errors = self.run_command("add", "Test Sans")
        self.assertEqual(code, 0)
        self.assertIn("[WARN] Polish letters: TestSans.ttf has no ą (U+0105), ć (U+0107), ", errors)
        self.assertNotIn("ó", errors)
        self.assertEqual(self.answer("add", "Test Sans")["messages"][-1]["code"], "font.letters")

    def test_font_that_starts_thin_gives_a_warning(self) -> None:
        self.offer(tiny_font(letters(POLISH), fvar=WEIGHTS))
        _, _, errors = self.run_command("add", "Test Sans")
        self.assertIn(
            f"[WARN] weights of {FONT}: 100 to 900 for a film page, film.json draws 100 and not 400, so look at",
            errors,
        )
        self.assertIn("font.weights", [message["code"] for message in self.answer("add", "Test Sans")["messages"]])

    def test_wrong_name_and_other_files_have_a_code(self) -> None:
        self.assertEqual(self.answer("add", "Tset Sans")["messages"][0]["code"], "font.unknown")
        touch(Path(FONT), b"own work")
        answer = self.answer("add", "Test Sans")
        self.assertEqual((answer["ok"], answer["messages"][0]["code"]), (False, "font.other_saved"))
        self.assertTrue(self.answer("add", "Test Sans", "--replace")["ok"])
        self.server.answers["/ofl/testsans/TestSans.ttf"] = b"<html>"
        self.assertEqual(self.answer("add", "Test Sans", "--replace")["messages"][0]["code"], "font.unusable")
        self.server.answers["/ofl/testsans/METADATA.pb"] = b" " * 2_000_000
        self.assertEqual(self.answer("add", "Test Sans")["messages"][0]["code"], "download.failed")


class CheckCommandTests(FontCommandTestCase):
    def setUp(self) -> None:
        super().setUp()
        touch(Path(FONT), tiny_font("Zawsze "))

    def film(self, text: str) -> None:
        film = {"duration_s": 2, "size": [1080, 1920], "background": "#000000", "font": FONT}
        touch(PROJECT / "data/film.json", json.dumps(film | {"scenes": [scene(text=text)]}).encode())

    def test_missing_character_fails_and_is_named(self) -> None:
        self.film("Zawsze że")
        code, _, errors = self.run_command("check", str(PROJECT))
        self.assertEqual(code, 1)
        self.assertRegex(errors, r"^\[FAIL\] scene 1: characters missing in .*TestSans\.ttf, .*: ż \(U\+017C\)\n$")
        answer = self.answer("check", str(PROJECT))
        self.assertEqual((answer["ok"], len(answer["data"]["problems"])), (False, 1))
        self.assertEqual(answer["messages"][0]["code"], "font.characters")

    def test_complete_font_passes(self) -> None:
        self.film("Zawsze")
        code, output, _ = self.run_command("check", str(PROJECT))
        self.assertEqual((code, output), (0, "[OK] no character is missing in the fonts that were checked\n"))
        self.assertEqual(self.answer("check", str(PROJECT))["messages"][0]["code"], "font.complete")

    def test_animated_film_is_opened_in_a_browser(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()):
            main(["init", "motion"])
        project = workspace.PROJECTS / "motion"
        note = "the film page names no font file for Georgia, so its characters were not checked"
        missing = "characters missing in a.ttf, first in 'że', use another font or change the text: ż (U+017C)"
        look = mock.patch("reelskit.project.font_check.check_animated_film", return_value=Findings([missing], [note]))
        with look as check:
            answer = self.answer("check", str(project))
        self.assertEqual(check.call_args.args[0].page, "work/projects/motion/film/index.html")
        self.assertEqual([message["code"] for message in answer["messages"]], ["font.not_checked", "font.characters"])

    def test_project_without_a_film_is_refused(self) -> None:
        self.assertEqual(self.run_command("check", str(PROJECT))[0], 2)
