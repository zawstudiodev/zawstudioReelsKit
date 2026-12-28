import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from reelskit.cli.app import main
from reelskit.project import shots
from reelskit.project.assets import AssetRecord
from reelskit.schema import SpecError


def asset(path: str, *tags: str) -> AssetRecord:
    return AssetRecord(id=path, kind="image", path=path, sha256="", tags=tags)


class MatchTests(unittest.TestCase):
    def test_found_possible_and_missing(self) -> None:
        records = [asset("a.png", "product", "close-up"), asset("b.png", "logos")]
        self.assertEqual(shots.match("Product close-up", records), (shots.FOUND, ("a.png",)))
        self.assertEqual(shots.match("the logo", records), (shots.FOUND, ("b.png",)))
        self.assertEqual(shots.match("product on a table", records), (shots.POSSIBLE, ("a.png",)))
        self.assertEqual(shots.match("team photo", records), (shots.MISSING, ()))


class ShotsTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(contextlib.chdir(folder))
        self.project = folder / "work/projects/demo"
        (self.project / "data").mkdir(parents=True)

    def storyboard(self, scenes: object) -> None:
        (self.project / "data/storyboard.json").write_text(json.dumps({"scenes": scenes}), encoding="utf-8")

    def test_each_need_once_with_the_longest_scene(self) -> None:
        self.storyboard(
            [
                {"title": "hook", "duration_s": 2, "needs": ["logo"]},
                {"title": "end", "duration_s": 4.5, "needs": ["Logo"]},
            ]
        )
        self.assertEqual(shots.shots(self.project, []), [shots.Shot("logo", "missing", (), ("hook", "end"), 4.5)])

    def test_wrong_storyboards_are_refused(self) -> None:
        for scenes in ([], [1], [{"duration_s": 0}], [{"duration_s": 2, "needs": "logo"}]):
            with self.subTest(scenes=scenes):
                self.storyboard(scenes)
                with self.assertRaises(SpecError):
                    shots.shots(self.project, [])

    def test_command_writes_one_line_for_each_missing_shot(self) -> None:
        self.storyboard([{"title": "hook", "duration_s": 3, "needs": ["logo", "team"]}])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["shots", str(self.project)]), 0)
        plan = (self.project / "out/shooting-plan.md").read_text(encoding="utf-8").splitlines()
        lines = [line for line in plan if line.startswith("- [ ]")]
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0], "- [ ] logo: 3 s or longer, 9:16 at 1080x1920 or more, for hook")
