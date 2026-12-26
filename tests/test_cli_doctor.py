import contextlib
import io
import json
import unittest
from collections.abc import Sequence
from unittest import mock

from reelskit import doctor, doctor_fix
from reelskit.cli.app import main
from reelskit.doctor import Finding
from reelskit.doctor_fix import InstallError
from reelskit.optional_filters import OptionalFilter

NAMES = doctor.ENGINES["motion"]
FILTERS = [OptionalFilter("zscale", True, True, "HDR"), OptionalFilter("whisper", False, False, "captions")]


class Computer:
    """A stand-in for this computer. A command that ran repairs its part, unless it is one of ``useless``."""

    def __init__(self, *broken: str, useless: Sequence[str] = (), failing: Sequence[str] = ()) -> None:
        self.broken = set(broken)
        self.useless = useless
        self.failing = failing
        self.ran: list[str] = []

    def examine(self, _: object) -> list[Finding]:
        return [Finding(name, name not in self.broken, "state", f"repair {name}") for name in NAMES]

    def run(self, command: list[str]) -> None:
        part = command[1]
        self.ran.append(" ".join(command))
        if part in self.failing:
            raise InstallError(f"this command ended with code 1, so no other command was started: get {part}")
        if part not in self.useless and command[-1] == "last":
            self.broken.discard(part)


def steps(part: str, _: str) -> list[list[str]]:
    return [["get", part], ["link", part, "last"]] if part == "ffmpeg" else [["get", part, "last"]]


class DoctorFixTests(unittest.TestCase):
    def setUp(self) -> None:
        self.lacking = ""
        self.enterContext(mock.patch.object(doctor, "check_filters", return_value=FILTERS))
        self.enterContext(mock.patch.object(doctor_fix, "commands", side_effect=steps))
        self.enterContext(mock.patch.object(doctor_fix, "missing_installer", side_effect=lambda _: self.lacking))

    def fix(self, computer: Computer, answers: Sequence[str], *options: str) -> tuple[int, str]:
        self.enterContext(mock.patch.object(doctor, "examine", side_effect=computer.examine))
        self.enterContext(mock.patch.object(doctor_fix, "run", side_effect=computer.run))
        output = io.StringIO()
        with (
            contextlib.redirect_stdout(output),
            contextlib.redirect_stderr(output),
            mock.patch("builtins.input", side_effect=[*answers, EOFError]) as asked,
        ):
            code = main(["doctor", "--fix", *options])
        self.questions = asked.call_count
        return code, output.getvalue()

    def test_every_command_is_shown_and_waits_for_a_yes(self) -> None:
        computer = Computer("ffmpeg", "packages", "chromium")
        code, output = self.fix(computer, ["y", "yes", "Y", "y"])
        self.assertEqual(code, 0)
        self.assertEqual(computer.ran, ["get ffmpeg", "link ffmpeg last", "get packages last", "get chromium last"])
        self.assertEqual(self.questions, 4)
        for part in ("ffmpeg", "packages", "chromium"):
            self.assertIn(f"command for {part}: get {part}", output)
            self.assertIn(f"[OK] installed: {part}", output)
        self.assertTrue(output.rstrip().endswith("[OK] ready engines: ffmpeg, motion"))

    def test_nothing_runs_without_a_yes(self) -> None:
        for answers in (["n", "n", "n"], ["", "", ""]):
            computer = Computer("ffmpeg", "chromium")
            with self.subTest(answers=answers):
                code, output = self.fix(computer, answers)
                self.assertEqual((code, computer.ran), (1, []))
                self.assertIn("[--] chromium: not installed, because you did not agree", output)
                self.assertEqual(output.count("ready engines"), 1)

    def test_nobody_there_to_answer(self) -> None:
        for options in ((), ("--json",)):
            computer = Computer("chromium")
            with self.subTest(options=options):
                code, output = self.fix(computer, [], *options)
                self.assertEqual((code, computer.ran), (2, []))
                self.assertIn("chromium was not installed, because nobody answered the question. Add --yes", output)

    def test_a_no_to_the_second_command_stops_only_this_part(self) -> None:
        computer = Computer("ffmpeg", "chromium")
        self.fix(computer, ["y", "n", "y"])
        self.assertEqual(computer.ran, ["get ffmpeg", "get chromium last"])

    def test_the_browser_waits_for_the_packages(self) -> None:
        computer = Computer("packages", "chromium")
        self.fix(computer, ["n"])
        self.assertEqual((computer.ran, self.questions), ([], 1))

    def test_a_failure_stops_everything_else(self) -> None:
        computer = Computer("ffmpeg", "packages", "chromium", failing=["ffmpeg"])
        code, output = self.fix(computer, ["y"] * 4)
        self.assertEqual((code, computer.ran), (2, ["get ffmpeg"]))
        self.assertIn("[FAIL] this command ended with code 1, so no other command was started: get ffmpeg", output)

    def test_program_that_this_terminal_does_not_find_yet(self) -> None:
        computer = Computer("ffmpeg", "chromium", useless=["ffmpeg"])
        code, output = self.fix(computer, ["y"] * 4)
        self.assertEqual(code, 1)
        self.assertIn("[WARN] ffmpeg was installed, but does not work yet. Open a new terminal", output)
        self.assertNotIn("installed: ffmpeg", output)
        self.assertEqual(computer.ran.count("get ffmpeg"), 1)
        self.assertIn("get chromium last", computer.ran)

    def test_missing_installer_asks_nothing(self) -> None:
        self.lacking = "winget"
        computer = Computer("ffmpeg")
        code, output = self.fix(computer, [])
        self.assertEqual((code, computer.ran, self.questions), (1, [], 0))
        self.assertIn("ffmpeg was not installed, because this computer has no winget. Install App", output)

    def test_working_computer_needs_nothing(self) -> None:
        code, output = self.fix(Computer("work folder"), [])
        self.assertEqual((code, self.questions), (1, 0))
        self.assertIn("[OK] nothing to install", output)

    def test_yes_shows_the_command_and_gives_the_new_state_as_json(self) -> None:
        computer = Computer("chromium")
        code, output = self.fix(computer, [], "--yes", "--json")
        content = json.loads(output)
        self.assertEqual((code, computer.ran, self.questions), (0, ["get chromium last"], 0))
        self.assertTrue(all(check["ok"] for check in content["data"]["checks"]))
        self.assertEqual(content["data"]["ready_engines"], ["ffmpeg", "motion"])
        found = [message["code"] for message in content["messages"]]
        self.assertLessEqual({"doctor.command", "doctor.installed", "doctor.optional_filters"}, set(found))
        self.assertNotIn("other", found)

    def test_yes_alone_has_no_effect(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()) as output:
            self.assertEqual(main(["doctor", "--yes"]), 2)
        self.assertIn("--yes works only with --fix", output.getvalue())


class FilterTableTests(unittest.TestCase):
    def doctor(self, *broken: str, filters: Sequence[OptionalFilter] = FILTERS) -> str:
        with (
            mock.patch.object(doctor, "examine", side_effect=Computer(*broken).examine),
            mock.patch.object(doctor, "check_filters", return_value=filters),
            contextlib.redirect_stdout(io.StringIO()) as output,
        ):
            main(["doctor"])
        return output.getvalue()

    def test_table_names_the_state_and_the_use(self) -> None:
        output = self.doctor()
        self.assertRegex(output, r"\nzscale +ready +HDR\nwhisper +missing +captions\n")
        self.assertIn("[--] optional filters: missing whisper\n       Full build of ffmpeg: ", output)
        self.assertNotIn("--fix", output)

    def test_full_build_does_not_help_without_a_driver(self) -> None:
        self.assertNotIn("Full build", self.doctor(filters=[OptionalFilter("libplacebo", True, False, "HDR")]))

    def test_broken_part_names_the_option_that_installs_it(self) -> None:
        output = self.doctor("ffmpeg")
        self.assertIn("Note: `reels doctor --fix` installs a missing part after a question", output)
        self.assertNotIn("Full build", output)


if __name__ == "__main__":
    unittest.main()
