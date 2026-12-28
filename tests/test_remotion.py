from __future__ import annotations

import json
import os
import tempfile
import unittest
import unittest.mock as mock
from pathlib import Path

from reelskit import doctor
from reelskit.delivery.profiles import SIZES
from reelskit.delivery.timing import Span
from reelskit.film import remotion
from reelskit.film.providers import get_provider
from reelskit.film.spec import FilmSpec
from reelskit.film.validation import validate_film

FILM = {
    "provider": "remotion",
    "duration_s": 5,
    "composition": "work/remotion/index.jsx",
    "remotion": {"id": "Title", "props": {"title": "Hello", "items": [1, 2]}},
}


class RemotionTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(folder.name)
        self.root = Path.cwd()
        Path("work/remotion").mkdir(parents=True)
        Path("work/remotion/index.jsx").write_text("", encoding="utf-8")

    def install(self) -> Path:
        cli = self.root / "work/remotion" / remotion.CLI
        cli.mkdir(parents=True)
        (cli / "package.json").write_text(json.dumps({"bin": {"remotion": "cli.js"}}), encoding="utf-8")
        return cli / "cli.js"

    def test_a_composition_is_valid_and_keeps_its_props(self) -> None:
        spec = FilmSpec.from_dict(FILM)
        self.assertEqual(validate_film(spec, self.root), [])
        assert spec.remotion is not None
        self.assertEqual(spec.remotion.props["items"], [1, 2])

    def test_a_missing_id_and_a_wrong_entry_are_named(self) -> None:
        spec = FilmSpec.from_dict(FILM | {"composition": "page.html", "remotion": None})
        found = validate_film(spec, self.root)
        self.assertTrue(any("entry file" in problem for problem in found), found)
        self.assertTrue(any("remotion is missing" in problem for problem in found), found)

    def test_the_provider_is_off_until_the_license_is_confirmed(self) -> None:
        with mock.patch.dict(os.environ, {remotion.SWITCH: ""}), mock.patch("subprocess.run") as run:
            self.assertFalse(get_provider("remotion").available())
            with self.assertRaisesRegex(RuntimeError, "paid license"):
                remotion.render(FilmSpec.from_dict(FILM), self.root, Path("out.mp4"), SIZES["1080p"], mock.Mock())
        run.assert_not_called()

    def test_only_an_installed_cli_is_used(self) -> None:
        entry = self.root / "work/remotion/index.jsx"
        with self.assertRaisesRegex(RuntimeError, "npm install"):
            remotion.find_cli(entry, self.root)
        script = self.install()
        self.assertEqual(remotion.find_cli(entry, self.root).resolve(), script.resolve())

    def test_the_range_of_a_preview_reaches_the_command(self) -> None:
        spec = FilmSpec.from_dict(FILM)
        command = remotion.build_render_command(
            ["node", "cli.js"], Path("index.jsx"), "Title", spec, Span(30, 60, 30), Path("raw.mp4"), SIZES["4k"]
        )
        self.assertIn("--frames=30-59", command)
        self.assertIn("--scale=2", command)

    def test_doctor_reports_remotion_only_when_a_project_uses_it(self) -> None:
        self.assertEqual(doctor.check_remotion(self.root), [])
        Path("work/projects/demo/data").mkdir(parents=True)
        Path("work/projects/demo/data/film.json").write_text(json.dumps(FILM), encoding="utf-8")
        with mock.patch.dict(os.environ, {remotion.SWITCH: ""}):
            (finding,) = doctor.check_remotion(self.root)
        self.assertFalse(finding.ok)
        self.assertIn("CLI was not found", finding.message)
