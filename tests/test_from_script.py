import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from reelskit.cli.app import main
from reelskit.project import from_script
from reelskit.project.scaffold import slug_from
from reelskit.standards import MIN_DURATION_S, MIN_SCRIPT_SCENE_S, SCRIPT_HEADING_SIZE, SCRIPT_TEXT_SIZE

SCRIPT = """---
title: not shown
---
# Spring **sale**

Every [bike](https://example.com) costs
less this week.
<!-- a note -->

- Come on Friday
- snake_case stays

```
code is not shown
```
"""


class FromScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.script = self.root / "script.md"

    def make(self, text: str) -> Path:
        self.script.write_text(text, encoding="utf-8")
        return from_script.from_script(self.script, self.root, self.root / "projects", "demo")

    def test_headings_paragraphs_and_items_become_parts_without_markdown(self) -> None:
        found = from_script.parts(SCRIPT)
        texts = ["Spring sale", "Every bike costs less this week.", "Come on Friday", "snake_case stays"]
        self.assertEqual([part.text for part in found], texts)
        self.assertEqual([part.heading for part in found], [True, False, False, False])

    def test_each_scene_has_time_to_read_it_and_follows_the_one_before(self) -> None:
        data = self.make(SCRIPT) / "data"
        film = json.loads((data / "film.json").read_text(encoding="utf-8"))
        scenes = film["scenes"]
        self.assertEqual([scene["size"] for scene in scenes[:2]], [SCRIPT_HEADING_SIZE, SCRIPT_TEXT_SIZE])
        self.assertEqual([scene["start"] for scene in scenes[1:]], [scene["end"] for scene in scenes[:-1]])
        self.assertEqual(scenes[0]["end"], MIN_SCRIPT_SCENE_S)
        self.assertEqual(film["font"], from_script.NO_FONT)
        config = json.loads((data / "reel.json").read_text(encoding="utf-8"))
        self.assertEqual(config["duration_s"], film["duration_s"])

    def test_a_short_script_still_makes_the_shortest_film(self) -> None:
        self.assertEqual(sum(from_script.seconds(from_script.parts("Hi"))), MIN_DURATION_S)

    def test_long_text_is_broken_into_lines(self) -> None:
        lines = from_script.wrap("word " * 30, SCRIPT_TEXT_SIZE, 800, None).split("\n")
        self.assertGreater(len(lines), 1)
        self.assertEqual(" ".join(lines).split(), ["word"] * 30)

    def test_a_script_without_text_or_too_long_creates_nothing(self) -> None:
        for text, problem in (("<!-- empty -->", "has no text"), ("word " * 900, "shorten it")):
            with self.subTest(problem=problem), self.assertRaisesRegex(ValueError, problem):
                self.make(text)
            self.assertFalse((self.root / "projects").exists())

    def test_a_script_and_pictures_cannot_make_one_project(self) -> None:
        errors = io.StringIO()
        projects = self.root / "projects"
        sources = ["--from-script", str(self.script), "--from-photos", str(self.root)]
        with contextlib.redirect_stderr(errors), self.assertRaises(SystemExit) as stop:
            main(["init", "demo", *sources, "--projects-root", str(projects)])
        self.assertEqual(stop.exception.code, 2)
        self.assertIn("not allowed with argument", errors.getvalue())
        self.assertFalse(projects.exists())

    def test_the_slug_comes_from_the_file_name(self) -> None:
        self.assertEqual(slug_from("Zażółć Script_2"), "zazolc-script-2")


if __name__ == "__main__":
    unittest.main()
