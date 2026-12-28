import contextlib
import io
import json
import os
import tempfile
import threading
import unittest
import unittest.mock as mock
from base64 import b64encode
from hashlib import sha256
from http.client import HTTPConnection
from pathlib import Path

from reelskit.cli.app import main
from reelskit.delivery import prompter
from reelskit.project.prompter import Part, read_script, storyboard
from reelskit.schema import SpecError
from support import scene, tiny_font, touch

BRIEF = """# Brief

| Goal | Tone |
|---|---|
| reach | calm |

## Storyboard

| Time | Shot | On-screen text | Sound |
|---|---|---|---|
| 0:00\u20130:03 | close-up | "It starts here" | music |
| 3-4.5 s | wide | **Read** this \\| that | |
| 0:04.5 - 0:06 | b-roll | — | |

| Time | Text |
|---|---|
| 0:00-0:09 | another table |
"""
CAPTIONS = [
    {"start": 0, "end": 0.5, "text": "one"},
    {"start": 0.5, "end": 1.6, "text": "two"},
    {"start": 2, "end": 3, "text": "three"},
]


class ProjectTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        previous = Path.cwd()
        os.chdir(folder.name)
        self.addCleanup(os.chdir, previous)
        self.project = Path("reel")
        (self.project / "data").mkdir(parents=True)

    def write(self, name: str, value: object) -> None:
        text = value if isinstance(value, str) else json.dumps(value)
        (self.project / name).write_text(text, "utf-8")

    def write_film(self) -> None:
        touch(Path("main.ttf"), tiny_font("abcdefgh"))
        scenes = [scene(start=0, end=2, text="first\nline", y=900), scene(start=2, end=5, text="second", y=900)]
        film = {"duration_s": 5, "size": [1080, 1920], "background": "#000000", "font": "main.ttf", "scenes": scenes}
        self.write("data/film.json", film)


class StoryboardTests(unittest.TestCase):
    def test_first_table_with_time_and_text(self) -> None:
        expected = (Part(0, 3, "It starts here"), Part(3, 4.5, "Read this | that"), Part(4.5, 6, ""))
        self.assertEqual(storyboard(BRIEF), expected)

    def test_script_column_wins_over_the_screen_text(self) -> None:
        table = "| Time | On-screen text | Script |\n|---|---|---|\n| 0-2 | short | the whole line |\n"
        self.assertEqual(storyboard(table), (Part(0, 2, "the whole line"),))

    def test_bad_time_names_its_line(self) -> None:
        for time in ("soon", "0:03-0:01"):
            with self.assertRaisesRegex(SpecError, "line 3"):
                storyboard(f"| Time | Text |\n|---|---|\n| {time} | a |\n")

    def test_no_table(self) -> None:
        self.assertEqual(storyboard("# Brief\n\n- Tone:\n"), ())


class SourceTests(ProjectTest):
    def test_text_film_gives_its_scenes(self) -> None:
        self.write_film()
        script = read_script(self.project)
        self.assertEqual(script.parts, (Part(0, 2, "first line"), Part(2, 5, "second")))
        self.assertEqual((script.source, script.duration, script.note), ("film.json", 5, ""))

    def test_storyboard_of_another_length_is_reported(self) -> None:
        self.write_film()
        self.write("brief.md", BRIEF.replace("0:04.5 - 0:06", "0:04.5 - 0:09"))
        self.assertIn("lasts 9 s and film.json 5 s", read_script(self.project).note)

    def test_storyboard_before_captions(self) -> None:
        self.write("brief.md", BRIEF)
        self.write("data/captions.json", {"captions": CAPTIONS})
        script = read_script(self.project)
        self.assertEqual((script.source, script.kind, script.duration), ("brief.md", "scene", 6))

    def test_captions_are_joined(self) -> None:
        self.write("data/captions.json", {"captions": CAPTIONS})
        script = read_script(self.project)
        self.assertEqual(script.parts, (Part(0, 1.6, "one two"), Part(2, 3, "three")))
        self.assertEqual(script.kind, "caption")

    def test_no_script(self) -> None:
        with self.assertRaisesRegex(FileNotFoundError, "there is no script"):
            read_script(self.project)


class PageTests(unittest.TestCase):
    def test_page_loads_nothing_and_holds_hostile_text_as_data(self) -> None:
        hostile = "</script><script>alert(1)</script>"
        page = prompter.build(hostile, {"parts": [hostile]})
        self.assertNotIn(hostile, page)
        self.assertIn("default-src 'none'", page)
        for address in ("http://", "https://", "src=", "url(", "@import"):
            self.assertNotIn(address, page)
        script = (prompter.TEMPLATE / "page.js").read_text("utf-8")
        self.assertIn(f"<script>{script}</script>", page)
        self.assertIn(b64encode(sha256(script.encode()).digest()).decode(), page)

    def get(self, server: prompter.PageServer, path: str, host: str | None = None) -> int:
        connection = HTTPConnection(prompter.LOCAL, server.server_port, timeout=10)
        self.addCleanup(connection.close)
        connection.request("GET", path, headers={"Host": host} if host else {})
        return connection.getresponse().status

    def test_server_gives_one_page_to_known_names(self) -> None:
        with prompter.PageServer((prompter.LOCAL, 0), "page", "/key/", local_only=True) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.shutdown)
            self.assertEqual(self.get(server, "/key/"), 200)
            self.assertEqual(self.get(server, "/"), 404)
            self.assertEqual(self.get(server, "/key/", "other.test"), 404)
            server.shutdown()


class CommandTests(ProjectTest):
    def run_command(self, *options: str) -> tuple[str, mock.MagicMock, mock.MagicMock]:
        self.write("brief.md", BRIEF)
        output = io.StringIO()
        with (
            mock.patch.object(prompter, "PageServer") as server,
            mock.patch.object(prompter, "network_address", return_value="192.168.0.7"),
            mock.patch("webbrowser.open") as browser,
            contextlib.redirect_stdout(output),
            contextlib.redirect_stderr(output),
        ):
            server.return_value.__enter__.return_value.server_port = 5000
            self.assertEqual(main(["prompter", str(self.project), *options]), 0)
        return output.getvalue(), server, browser

    def test_only_this_computer_by_default(self) -> None:
        output, server, browser = self.run_command()
        self.assertEqual(server.call_args.args[0], ("127.0.0.1", 0))
        self.assertEqual(server.call_args.args[2], "/")
        self.assertTrue(server.call_args.kwargs["local_only"])
        browser.assert_called_once_with("http://127.0.0.1:5000/")
        self.assertIn("3 scenes in 6 s from brief.md", output)

    def test_phone_only_when_asked_and_with_a_random_path(self) -> None:
        output, server, browser = self.run_command("--phone")
        address, _, path = server.call_args.args
        self.assertEqual(address, ("0.0.0.0", 0))
        self.assertRegex(path, r"^/[\w-]{12}/$")
        self.assertIn(f"http://192.168.0.7:5000{path}", output)
        self.assertIn("everyone in your network", output)
        browser.assert_not_called()

    def test_no_browser_when_not_wanted(self) -> None:
        self.run_command("--no-open")[2].assert_not_called()


if __name__ == "__main__":
    unittest.main()
