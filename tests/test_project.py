import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from reelskit.project.config import check_project, default_config, validate_config
from reelskit.project.margins import Element, violations
from reelskit.project.scaffold import FOLDERS, scaffold


class ScaffoldTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_expected_layout_is_created(self) -> None:
        target = scaffold(self.root, "summer-in-gdansk")
        for folder in FOLDERS:
            self.assertTrue((target / folder).is_dir(), folder)
        self.assertIn("# Brief: summer-in-gdansk", (target / "brief.md").read_text(encoding="utf-8"))

    def test_bad_slug_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            scaffold(self.root, "Bad Name")

    def test_existing_project_is_not_overwritten(self) -> None:
        scaffold(self.root, "reel")
        with self.assertRaises(FileExistsError):
            scaffold(self.root, "reel")


class ConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        self.project = scaffold(Path(self.enterContext(tempfile.TemporaryDirectory())), "reel")

    def configure(self, **changes: Any) -> None:
        path = self.project / "data" / "reel.json"
        path.write_text(json.dumps(default_config("reel") | changes), encoding="utf-8")

    def test_fresh_project_passes(self) -> None:
        self.assertEqual(check_project(self.project), [])

    def test_settings_written_by_older_versions_still_pass(self) -> None:
        self.configure(resolution=[1080, 1920], fps=60)
        self.assertEqual(check_project(self.project), [])

    def test_unknown_delivery_choices_are_reported(self) -> None:
        self.configure(resolution=[1920, 1080], content="opera", platform="radio", quality="best")
        self.assertEqual(len(check_project(self.project)), 4)

    def test_margin_violation_is_reported(self) -> None:
        self.configure(elements=[{"name": "card", "x": 10, "width": 300}])
        self.assertEqual(check_project(self.project), ["card: left edge at 10 px, minimum is 130 px"])

    def test_invalid_element_is_reported(self) -> None:
        self.configure(elements=[{"name": "card"}])
        self.assertIn("invalid element", check_project(self.project)[0])

    def test_broken_json_is_reported(self) -> None:
        (self.project / "data" / "reel.json").write_text("{", encoding="utf-8")
        self.assertIn("invalid JSON", check_project(self.project)[0])

    def test_wrong_fps_and_format_are_reported(self) -> None:
        errors = validate_config(default_config("reel") | {"fps": 29, "format": "16:9"})
        self.assertEqual(errors, ["format must be 9:16", "fps must be one of: auto, 24, 25, 30, 50, 60"])


class MarginTests(unittest.TestCase):
    def test_element_inside_the_safe_area_passes(self) -> None:
        self.assertEqual(violations([Element("title", x=130, width=820)]), [])

    def test_each_crossed_edge_is_reported(self) -> None:
        self.assertEqual(violations([Element("label", 20, 137)]), ["label: left edge at 20 px, minimum is 130 px"])
        self.assertEqual(violations([Element("text", 900, 200)]), ["text: right edge at 1100 px, maximum is 950 px"])

    def test_negative_width_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            Element("bad", x=0, width=-1)


if __name__ == "__main__":
    unittest.main()
