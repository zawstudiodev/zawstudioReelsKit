import contextlib
import io
import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.cli.app import main
from reelskit.delivery.profiles import PLATFORMS
from reelskit.film.providers import FfmpegProvider
from reelskit.standards import PLATFORM_MAX_AGE_DAYS
from support import scene, tiny_font, touch

SHARED = "the platform all stands for instagram, tiktok and youtube, choose another platform for its own limits"
NO_ZONES = "x publishes no covered zones, so the kit uses the ones of the platform all"


class PlatformCommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.output = self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.errors = self.enterContext(contextlib.redirect_stderr(io.StringIO()))

    def write(self, platform: str, length: float = 4, ratio: str = "9:16", **changes: Any) -> None:
        touch(Path("Main.ttf"), tiny_font("A"))
        text = scene(end=length) | changes
        film = {"duration_s": length, "size": [1080, 1920], "background": "#101018", "font": "Main.ttf"}
        reel = {"slug": "reel", "format": ratio, "platform": platform, "duration_s": length, "elements": []}
        touch(Path("reel/data/film.json"), json.dumps(film | {"scenes": [text]}).encode())
        touch(Path("reel/data/reel.json"), json.dumps(reel | {"fps": "auto", "resolution": "auto"}).encode())

    def run_json(self, *arguments: str) -> Any:
        self.output.truncate(0)
        self.output.seek(0)
        main([*arguments, "--json"])
        return json.loads(self.output.getvalue())

    def texts(self, *arguments: str) -> list[str]:
        return [message["text"].rstrip(".") for message in self.run_json(*arguments)["messages"]]

    def test_new_project_says_which_platforms_it_is_for(self) -> None:
        for name, note in (("all", SHARED), ("x", NO_ZONES), ("facebook", None)):
            with self.subTest(name):
                texts = self.texts("init", f"for-{name}", "--platform", name)
                self.assertEqual([text for text in texts if text in (SHARED, NO_ZONES)], [note] if note else [])

    def test_check_warns_about_a_film_that_the_platform_could_refuse(self) -> None:
        for name, length, ratio, warning in (
            ("facebook", 120, "9:16", "the film is 120 s long, the limit for facebook is 90 s"),
            ("snapchat", 4, "9:16", "the film is 4 s long, snapchat needs at least 5 s"),
            ("pinterest", 30, "16:9", "the film is 16:9, pinterest asks for 9:16, 4:5 or 1:1"),
            ("linkedin", 120, "16:9", None),
        ):
            with self.subTest(name):
                self.write(name, length, ratio)
                content = self.run_json("check", "reel")
                found = [message["text"] for message in content["messages"] if message["level"] == "warn"]
                self.assertEqual((content["ok"], found), (True, [warning] if warning else []))
                self.assertEqual(content["data"]["platforms"], [name])

    def test_check_knows_the_buttons_at_the_right_side(self) -> None:
        self.write("pinterest", align="right")
        content = self.run_json("check", "reel")
        problem = "right edge at 950 px, pinterest covers everything right of 885 px"
        self.assertEqual([message["code"] for message in content["messages"]], ["margin.right"])
        self.assertTrue(content["messages"][0]["text"].endswith(problem), content["messages"])
        self.assertEqual(content["data"]["safe_area"], {"left": 130, "right": 885, "top": 270, "bottom": 1130})

    def test_advice_belongs_to_the_platform_of_the_question(self) -> None:
        self.write("facebook", length=100)
        self.assertIn("the film is 100 s long, the limit for facebook is 90 s", self.texts("recommend", "reel"))
        content = self.run_json("recommend", "reel", "--platform", "x")
        texts = [message["text"].rstrip(".") for message in content["messages"]]
        self.assertIn(NO_ZONES, texts)
        self.assertFalse(any("facebook" in text for text in texts), texts)
        self.assertEqual((content["data"]["platforms"], content["data"]["recommended"]["size"]), (["x"], "720p"))

    def test_render_and_review_sheet_say_the_same(self) -> None:
        note = "the film is 4 s long, snapchat needs at least 5 s"
        self.write("snapchat")
        with mock.patch.object(FfmpegProvider, "render", side_effect=ValueError("drawn")):
            self.assertIn(note, self.texts("render", "reel"))
            self.assertNotIn(note, self.texts("render", "reel", "--to", "1"))
        self.write("x")
        with mock.patch("reelskit.film.sheet.contact_sheet") as sheet:
            self.assertIn(NO_ZONES, self.texts("frames", "reel", "--zones"))
            self.assertNotIn(NO_ZONES, self.texts("frames", "reel"))
        self.assertEqual(sheet.call_count, 2)

    def test_profiles_print_every_limit_with_its_source(self) -> None:
        self.assertEqual(main(["profiles"]), 0)
        text = self.output.getvalue()
        for name, platform in PLATFORMS.items():
            with self.subTest(name):
                self.assertGreaterEqual(text.count(f"\n{name} "), 2 + len(platform.sources))
                self.assertTrue(all(source in text for source in platform.sources))
        self.assertIn(f"Note: {SHARED}.", text)
        platform = self.run_json("profiles")["data"]["platforms"]["facebook"]
        self.assertEqual(platform["checked"], str(PLATFORMS["facebook"].checked))
        self.assertEqual(platform["sources"], list(PLATFORMS["facebook"].sources))

    def test_old_limits_give_a_warning_with_the_way_out(self) -> None:
        self.write("facebook")
        late = PLATFORMS["facebook"].checked + timedelta(days=PLATFORM_MAX_AGE_DAYS + 1)
        self.enterContext(mock.patch("reelskit.cli.delivery.date")).today.return_value = late
        for command, count in ((("recommend", "reel"), 1), (("profiles",), len(PLATFORMS))):
            with self.subTest(command):
                self.errors.truncate(0)
                self.errors.seek(0)
                self.assertEqual(main([*command]), 0)
                found = self.errors.getvalue().splitlines()
                self.assertEqual(len([line for line in found if "more than six months ago" in line]), count)
                self.assertTrue(all(line.startswith("[WARN] ") for line in found), found)


if __name__ == "__main__":
    unittest.main()
