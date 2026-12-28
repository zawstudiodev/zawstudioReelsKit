from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from reelskit.cli import app
from reelskit.project import film_results

YOUTUBE = (
    "Video title,URL,Views,Average view duration,Shares\n"
    'Summer sale,https://youtu.be/abc,"1,234",0:00:12,5\n'
    "Total,,9999,,\n"
    ",,9999,,\n"
)
TIKTOK = (
    "Video link;Caption;Video views;Average watch time;Total shares\n"
    "https://www.tiktok.com/@a/video/1;Summer sale;80;7,5s;--\n"
)


class ResultsTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(contextlib.chdir(folder.name))
        self.root = Path(folder.name)
        data = self.root / "work" / "projects" / "summer-sale" / "data"
        data.mkdir(parents=True)
        film = {
            "duration_s": 9,
            "size": [1080, 1920],
            "background": "#000000",
            "font": "font.ttf",
            "scenes": [{"start": 0.5, "end": 9, "text": "Hi", "size": 90}],
        }
        (data / "film.json").write_text(json.dumps(film), encoding="utf-8")

    def run_cli(self, *args: str, answers: str = "") -> tuple[int, str]:
        out = io.StringIO()
        with (
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(out),
            unittest.mock.patch("sys.stdin", io.StringIO(answers)),
        ):
            code = app.main(list(args))
        return code, out.getvalue()

    def export(self, name: str, text: str, encoding: str = "utf-8-sig") -> str:
        (self.root / name).write_text(text, encoding=encoding)
        return name

    def test_files_of_two_platforms_are_imported_once(self) -> None:
        for name, text in (("y.csv", YOUTUBE), ("t.csv", TIKTOK), ("y.csv", YOUTUBE)):
            code, out = self.run_cli("results", "import", self.export(name, text))
            self.assertEqual(code, 0, out)
        rows = {row.platform: row for row in film_results.load()}
        self.assertEqual(len(film_results.load()), 3)
        self.assertEqual((rows["tiktok"].views, rows["tiktok"].watch_s, rows["tiktok"].shares), (80, 7.5, None))
        self.assertEqual(rows["tiktok"].project, "summer-sale")
        youtube = next(row for row in film_results.load() if row.link == "https://youtu.be/abc")
        self.assertEqual((youtube.views, youtube.watch_s, youtube.shares, youtube.platform), (1234, 12, 5, "youtube"))

    def test_report_shows_facts_and_says_that_films_are_too_few(self) -> None:
        self.run_cli("results", "import", self.export("t.csv", TIKTOK, "utf-16"))
        code, out = self.run_cli("results")
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"summer-sale +tiktok +80 +7\.5 +- +9 +0\.5 +1 +-")
        self.assertIn("Too few films for a conclusion: 1 with results", out)
        self.assertIn("do not show what caused them", out)

    def test_an_unclear_title_is_asked_and_the_answer_kept(self) -> None:
        file = self.export("a.csv", "title,views\nOur summer sale is here,3\n")
        code, out = self.run_cli("results", "import", file, answers="1\n")
        self.assertEqual(code, 0, out)
        self.assertIn("Which project is", out)
        _, out = self.run_cli("results", "import", file)
        self.assertNotIn("Which project is", out)
        self.assertEqual(film_results.load()[0].project, "summer-sale")

    def test_without_an_answer_the_video_has_no_project_until_match_names_it(self) -> None:
        file = self.export("a.csv", "title,views\nsummer sale today,3\n")
        _, out = self.run_cli("results", "import", file)
        self.assertIn("No project for these videos", out)
        self.assertEqual(film_results.load()[0].project, "")
        self.run_cli("results", "import", file, "--match", "summer sale today=summer-sale")
        self.assertEqual(film_results.load()[0].project, "summer-sale")

    def test_wrong_input_is_refused_and_stores_nothing(self) -> None:
        cases = {
            "name it with --column views=HEADER": ("title,seen\na,1\n", []),
            "is not a number of views": ("title,views\na,many\n", []),
            "is not a watch time": ("title,views,average watch time\na,1,soon\n", []),
            "with a project in work/projects": ("title,views\na,1\n", ["--match", "a=nothing"]),
            "names a video that is not in the file": ("title,views\na,1\n", ["--match", "b=summer-sale"]),
            "names a column that": ("title,views\na,1\n", ["--column", "shares=Nope"]),
        }
        for message, (text, options) in cases.items():
            with self.subTest(message):
                code, out = self.run_cli("results", "import", self.export("a.csv", text), *options)
                self.assertNotEqual(code, 0)
                self.assertIn(message, out)
                self.assertEqual(film_results.load(), [])

    def test_a_named_column_is_read(self) -> None:
        file = self.export("a.csv", "Film\tSeen\nsummer sale\t12\n")
        code, out = self.run_cli("results", "import", file, "--column", "title=Film", "--column", "views=Seen")
        self.assertEqual(code, 0, out)
        self.assertEqual(film_results.load()[0].views, 12)


if __name__ == "__main__":
    unittest.main()
