import contextlib
import json
import tempfile
import unittest
from pathlib import Path

from reelskit.project import blocks, config, shots, templates

NAMES = ("before-after", "event", "list", "product-launch", "quote", "tutorial")


class TemplateTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(contextlib.chdir(folder))
        self.projects = folder / "work/projects"

    def test_every_template_makes_a_valid_project(self) -> None:
        self.assertEqual(tuple(item.name for item in templates.built_in()), NAMES)
        for template in templates.built_in():
            with self.subTest(template.name):
                project = templates.create(self.projects, template.name, template.name)
                self.assertEqual(config.check_project(project), [])
                motion = json.loads((project / "data/motion.json").read_text(encoding="utf-8"))
                self.assertEqual(motion["page"], f"work/projects/{template.name}/film/index.html")
                self.assertEqual(config.film_length(project), motion["duration"])
                seconds = sum(scene[1] for scene in shots.read_storyboard(project))
                self.assertEqual(seconds, motion["duration"])
                for name in template.blocks:
                    self.assertTrue((project / "film/blocks" / blocks.find(name).source.name).is_file())
                self.assertIn("sample", (project / "brief.md").read_text(encoding="utf-8").casefold())
                self.assertIn("Sample", (project / "film/film.js").read_text(encoding="utf-8"))

    def test_folder_of_the_user_is_a_template(self) -> None:
        own = templates.create(self.projects, "studio", "quote")
        (own / "film/note.txt").write_text("ours", encoding="utf-8")
        project = templates.create(self.projects, "client", str(own))
        self.assertEqual((project / "film/note.txt").read_text(encoding="utf-8"), "ours")
        self.assertEqual(json.loads((project / "data/reel.json").read_text(encoding="utf-8"))["slug"], "client")

    def test_unknown_name_and_folder_without_a_film(self) -> None:
        with self.assertRaisesRegex(ValueError, "there is no template 'nothing'"):
            templates.create(self.projects, "demo", "nothing")
        with self.assertRaisesRegex(ValueError, "cannot be a template"):
            templates.create(self.projects, "demo", ".")
        self.assertFalse((self.projects / "demo").exists())

    def test_answers_of_the_brief_and_the_notes_of_the_template_are_both_kept(self) -> None:
        answers = {"goal": "ten enquiries", "length": "15", "platform": "tiktok"}
        project = templates.create(self.projects, "client", "list", platform="tiktok", answers=answers)
        brief = (project / "brief.md").read_text(encoding="utf-8")
        self.assertIn("# Brief: client", brief)
        self.assertIn("- Goal: ten enquiries", brief)
        self.assertIn("## From the template", brief)
        self.assertIn("### Scenes", brief)
        settings = json.loads((project / "data/reel.json").read_text(encoding="utf-8"))
        self.assertEqual((settings["target_seconds"], settings["platform"]), (15.0, "tiktok"))
