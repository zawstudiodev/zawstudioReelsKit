import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from pexels_answers import KEY, answer, one, photo, video
from reelskit.cli.app import main
from reelskit.integrations import pexels
from reelskit.project import stock
from stand_in_server import Answer, StandInServer, stand_in
from support import touch

SEARCH = "/videos/search?query=coffee&per_page=15&page=1&orientation=portrait"
CLIP = "work/assets/video/pexels-1234.mp4"


class StockTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.server: StandInServer = self.enterContext(stand_in())
        self.enterContext(mock.patch.object(pexels, "API", self.server.address))
        self.enterContext(mock.patch.dict(os.environ, {"REELS_PEXELS_TOKEN": KEY}))
        self.server.answers = {
            SEARCH: answer(2, videos=[video(self.server), video(self.server, 5)]),
            "/videos/videos/1234": one(video(self.server)),
            "/photos/7": one(photo(self.server)),
            "/files/1080.mp4": b"clip",
            "/photos/7/pexels-photo-7.jpeg": b"photo",
            "/previews/1234.jpeg": b"preview",
        }

    def run_command(self, *arguments: str, reply: str | None = None) -> tuple[int, str, str]:
        with (
            contextlib.redirect_stdout(io.StringIO()) as output,
            contextlib.redirect_stderr(io.StringIO()) as errors,
            mock.patch("builtins.input", side_effect=EOFError if reply is None else [reply]),
        ):
            code = main(["stock", *arguments])
        self.assertNotIn(KEY, output.getvalue() + errors.getvalue())
        return code, output.getvalue(), errors.getvalue()

    def answer(self, *arguments: str) -> dict[str, Any]:
        found: dict[str, Any] = json.loads(self.run_command(*arguments, "--json")[1])
        return found


class TermsTests(StockTestCase):
    def test_nothing_is_sent_before_a_person_agrees(self) -> None:
        for arguments in (["search", "coffee"], ["add", "pexels-video-1234"]):
            for reply, expected in ((None, 2), ("n", 1), ("", 1)):
                with self.subTest(arguments=arguments, reply=reply):
                    code, output, _ = self.run_command(*arguments, reply=reply)
                    self.assertEqual((code, self.server.requests), (expected, []))
                    self.assertIn("https://www.pexels.com/license/", output)
        self.assertFalse(Path("work").exists())

    def test_terms_are_shown_once(self) -> None:
        first = self.run_command("add", "pexels-video-1234", reply="y")
        second = self.run_command("add", "pexels-photo-7")
        self.assertEqual((first[0], second[0]), (0, 0))
        self.assertIn(pexels.TERMS, first[1])
        self.assertNotIn("Terms of", second[1])

    def test_yes_still_shows_the_terms_the_first_time(self) -> None:
        self.assertIn(pexels.TERMS, self.run_command("search", "coffee", "--yes")[1])

    def test_missing_key_is_named_before_the_terms(self) -> None:
        with mock.patch.dict(os.environ):
            del os.environ["REELS_PEXELS_TOKEN"]
            code, output, errors = self.run_command("search", "coffee")
        self.assertEqual((code, output, self.server.requests), (2, "", []))
        self.assertIn("REELS_PEXELS_TOKEN", errors)


class SearchTests(StockTestCase):
    def setUp(self) -> None:
        super().setUp()
        stock.remember_terms(Path.cwd())

    def without_ffmpeg(self, *arguments: str) -> tuple[int, str, str]:
        with mock.patch("shutil.which", return_value=None):
            return self.run_command("search", *arguments)

    def test_results_name_the_library_and_every_author(self) -> None:
        code, output, errors = self.without_ffmpeg("coffee")
        self.assertEqual((code, errors), (0, "[WARN] ffmpeg not found in PATH, so there is no contact sheet\n"))
        self.assertIn("Clips from Pexels, https://www.pexels.com: 1 to 2 of 2\n", output)
        self.assertRegex(output, r"1 +pexels-video-1234 +2160x3840 +14 s +Ada Nowak +hot coffee\n")
        self.assertIn("reels stock add pexels-video-1234\n", output)
        self.assertEqual(self.server.paths, [SEARCH])

    def test_sheet_shows_the_previews_that_were_loaded(self) -> None:
        with (
            mock.patch("shutil.which", return_value="ffmpeg"),
            mock.patch("reelskit.delivery.picture_grid.save_grid") as grid,
        ):
            code, output, errors = self.run_command("search", "coffee")
        self.assertEqual(code, 0)
        self.assertRegex(errors, r"^\[WARN\] no preview of pexels-video-5: 127\.0\.0\.1:\d+ answered with status 404")
        pictures, out = grid.call_args.args
        self.assertEqual((list(pictures), out), ([1], Path("work/stock/coffee-video.jpg")))
        self.assertIn(f"[OK] saved the contact sheet: {out}\n", output)
        self.assertNotIn(KEY, [value for _, headers in self.server.requests[1:] for value in headers.values()])

    def test_later_page_goes_on_with_its_numbers(self) -> None:
        self.server.answers[SEARCH.replace("page=1&", "page=2&")] = answer(16, videos=[video(self.server)])
        self.assertIn(": 16 to 16 of 16\n", self.without_ffmpeg("coffee", "--page", "2")[1])

    def test_json_has_the_results(self) -> None:
        with mock.patch("shutil.which", return_value=None):
            found = self.answer("search", "coffee")
        self.assertEqual([message["code"] for message in found["messages"]][1:3], ["stock.no_sheet", "other"])
        self.assertEqual((found["ok"], found["data"]["total"]), (True, 2))
        self.assertEqual(found["data"]["results"][0]["id"], "pexels-video-1234")

    def test_no_result_is_a_warning(self) -> None:
        self.server.answers[SEARCH] = answer(0, videos=[])
        found = self.answer("search", "coffee")
        self.assertEqual((found["ok"], found["data"]), (True, {"total": 0, "results": []}))
        self.assertEqual(found["messages"][0]["code"], "stock.nothing_found")

    def test_wrong_sheet_type_is_refused_before_a_request(self) -> None:
        code, _, _ = self.run_command("search", "coffee", "--out", "sheet.txt")
        self.assertEqual((code, self.server.requests), (2, []))


class AddTests(StockTestCase):
    def setUp(self) -> None:
        super().setUp()
        stock.remember_terms(Path.cwd())

    def test_clip_is_saved_with_a_complete_entry(self) -> None:
        code, output, errors = self.run_command("add", "pexels-video-1234")
        self.assertEqual((code, errors, Path(CLIP).read_bytes()), (0, "", b"clip"))
        self.assertIn(f"[OK] video saved: {CLIP}\n", output)
        self.assertIn(
            "[OK] source of the video: Ada Nowak on www.pexels.com, 1080x1920, Pexels License, "
            "https://www.pexels.com/video/hot-coffee-1234/\n",
            output,
        )
        [entry] = json.loads(Path("work/assets/manifest.json").read_text(encoding="utf-8"))["assets"]
        self.assertTrue(all(entry[name] for name in ("license", "source", "author", "author_link", "downloaded")))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["assets", "verify"]), 0)

    def test_json_names_the_new_files(self) -> None:
        found = self.answer("add", "https://www.pexels.com/photo/coffee-with-milk-7/")
        self.assertEqual([message["code"] for message in found["messages"]], ["stock.saved", "stock.source"])
        files = [Path("work/assets/photos/pexels-7.jpeg"), Path("work/assets/manifest.json")]
        self.assertEqual([Path(name) for name in found["files"]], files)
        self.assertEqual(found["data"]["entry"]["title"], "Coffee with milk")

    def test_second_run_sends_nothing(self) -> None:
        self.run_command("add", "pexels-video-1234")
        self.server.requests.clear()
        found = self.answer("add", "pexels-video-1234")
        self.assertEqual((found["ok"], found["files"], self.server.requests), (True, [], []))
        self.assertEqual(found["messages"][0]["code"], "stock.saved_earlier")

    def test_every_refusal_has_a_code(self) -> None:
        touch(Path("work/assets/photos/pexels-7.jpeg"), b"own")
        self.server.answers["/photos/1"] = Answer(status=429)
        self.server.answers["/photos/2"] = Answer(status=401)
        self.server.answers["/photos/3"] = b"<html>"
        for number, code in (
            ("coffee", "stock.wrong_id"),
            ("pexels-photo-1", "stock.limit"),
            ("pexels-photo-2", "stock.key_refused"),
            ("pexels-photo-3", "stock.unreadable"),
            ("pexels-photo-4", "stock.unknown"),
            ("pexels-photo-7", "stock.other_file"),
        ):
            with self.subTest(number=number):
                found = self.answer("add", number)
                self.assertEqual((found["ok"], found["messages"][0]["code"]), (False, code))
        with mock.patch.dict(os.environ, {"REELS_PEXELS_TOKEN": f"{KEY}\n{KEY}"}):
            self.assertEqual(self.answer("add", "pexels-photo-1")["messages"][0]["code"], "token.unusable")


if __name__ == "__main__":
    unittest.main()
