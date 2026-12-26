import contextlib
import io
import json
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path
from unittest import mock

from reelskit import doctor, doctor_fix
from reelskit.agents.skills import SKILLS_DIR
from reelskit.agents.sync import TARGETS
from reelskit.cli.app import main
from reelskit.doctor import Finding
from reelskit.doctor_fix import InstallError

PROJECT = "work/projects/first-film"
COMMAND = ["get", "chromium"]


class SetupTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(contextlib.chdir(self.root))
        self.broken = {"chromium"}
        self.enterContext(mock.patch.object(doctor, "examine", side_effect=self.examine))
        self.enterContext(mock.patch.object(doctor_fix, "commands", return_value=[COMMAND]))
        self.enterContext(mock.patch.object(doctor_fix, "missing_installer", return_value=""))
        self.process = self.enterContext(
            mock.patch.object(doctor_fix, "run", side_effect=lambda _: self.broken.clear())
        )

    def examine(self, _: Path) -> list[Finding]:
        return [Finding(name, name not in self.broken, "state", f"repair {name}") for name in doctor.ENGINES["motion"]]

    def setup_folder(self, *arguments: str, answers: Sequence[str] = ()) -> tuple[int, str]:
        output = io.StringIO()
        with (
            contextlib.redirect_stdout(output),
            contextlib.redirect_stderr(output),
            mock.patch("builtins.input", side_effect=[*answers, EOFError]),
        ):
            code = main(["setup", *arguments])
        return code, output.getvalue()

    def test_missing_part_is_installed_after_a_yes(self) -> None:
        code, output = self.setup_folder("films", answers=["y"])
        self.assertEqual(code, 0)
        self.process.assert_called_once_with(COMMAND)
        self.assertTrue((self.root / "films" / PROJECT / "brief.md").is_file())
        self.assertIn("command for chromium: get chromium", output)
        self.assertIn("[OK] ready engines: ffmpeg, motion", output)
        steps = output.partition("Next steps:\n")[2].splitlines()
        self.assertTrue(steps[0].startswith(f"  1. open a terminal in {self.root / 'films'}, "))
        self.assertEqual(steps[1], f"  2. run `reels render {PROJECT}`")

    def test_folder_is_ready_also_when_nobody_answers(self) -> None:
        code, output = self.setup_folder()
        self.assertEqual(code, 0)
        self.process.assert_not_called()
        self.assertIn("nobody answered, so the missing parts were not installed", output)
        self.assertIn("  1. run `reels doctor --fix`, because the sample animation needs the missing parts\n", output)
        self.assertTrue((self.root / PROJECT).is_dir())

    def test_failed_installation_is_an_error_after_the_folder_was_made(self) -> None:
        self.process.side_effect = InstallError("this command ended with code 1, so no other command was started: get")
        code, output = self.setup_folder("--yes")
        self.assertNotEqual(code, 0)
        self.assertIn("this command ended with code 1", output)
        self.assertTrue((self.root / PROJECT).is_dir())

    def test_existing_project_is_the_one_to_render(self) -> None:
        (self.root / "work/projects/summer").mkdir(parents=True)
        code, output = self.setup_folder("--yes")
        self.assertEqual(code, 0)
        self.assertIn("projects that were already there: 1", output)
        self.assertIn("  1. run `reels render work/projects/summer`", output)

    def test_every_agent_gets_the_skills_in_the_new_folder(self) -> None:
        for agent, folder in TARGETS.items():
            with self.subTest(agent=agent):
                self.assertEqual(self.setup_folder("films", "--agent", agent, "--yes")[0], 0)
                self.assertTrue((self.root / "films" / (folder or SKILLS_DIR) / "reel-brief" / "SKILL.md").is_file())

    def test_json_names_the_folder_and_the_project(self) -> None:
        code, output = self.setup_folder("films", "--yes", "--json")
        result = json.loads(output)
        self.assertEqual((code, result["ok"]), (0, True))
        self.assertEqual(result["data"]["folder"], str(self.root / "films"))
        self.assertEqual(result["data"]["project"], PROJECT)
        self.assertEqual([Path(name) for name in result["files"]], [self.root / "films" / PROJECT])
        self.assertEqual(result["data"]["ready_engines"], ["ffmpeg", "motion"])
        self.assertNotIn("other", {message["code"] for message in result["messages"]})


if __name__ == "__main__":
    unittest.main()
