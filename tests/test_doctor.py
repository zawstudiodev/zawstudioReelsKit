import contextlib
import io
import tempfile
import unittest
import unittest.mock as mock
from pathlib import Path
from typing import ClassVar

from reelskit import doctor
from reelskit.cli.app import main
from reelskit.doctor import Finding
from reelskit.motion import render
from reelskit.motion.camera import MotionError

SYSTEMS = ("win32", "darwin", "linux")
FILTER_LIST = " T.. drawtext          V->V       Draw text.\n ... loudnorm          A->A       EBU R128.\n"
TMIX = " TSC tmix              V->V       Mix frames.\n"
ENCODER_LIST = " V....D libx264              H.264\n A....D aac                  AAC\n"


class FfmpegTests(unittest.TestCase):
    def check(self, filters: str, system: str = "linux") -> Finding:
        def run(command: list[str], **_: object) -> mock.Mock:
            return mock.Mock(stdout=filters if "-filters" in command else ENCODER_LIST)

        with mock.patch("reelskit.doctor.subprocess.run", run), mock.patch("shutil.which"):
            return doctor.check_ffmpeg(system)

    def test_complete_build_is_accepted(self) -> None:
        self.assertTrue(self.check(FILTER_LIST + TMIX).ok)

    def test_missing_filter_is_named(self) -> None:
        finding = self.check(FILTER_LIST, "darwin")
        self.assertFalse(finding.ok)
        self.assertIn("no tmix", finding.message)
        self.assertIn("ffmpeg-full", finding.fix)

    def test_missing_program_gives_the_command_for_each_system(self) -> None:
        for system, program in zip(SYSTEMS, ("winget", "brew", "apt"), strict=True):
            with self.subTest(system=system), mock.patch("reelskit.doctor.shutil.which", return_value=None):
                finding = doctor.check_ffmpeg(system)
                self.assertFalse(finding.ok)
                self.assertIn("ffmpeg and ffprobe not found", finding.message)
                self.assertIn(program, finding.fix)


class StabilizeTests(unittest.TestCase):
    def check(self, filters: str, program: str | None = "ffmpeg") -> Finding:
        with (
            mock.patch("reelskit.doctor.subprocess.run", return_value=mock.Mock(stdout=filters)),
            mock.patch("reelskit.doctor.shutil.which", return_value=program),
        ):
            return doctor.check_stabilizing("darwin")

    def test_build_with_both_filters_can_steady_a_clip(self) -> None:
        finding = self.check(" ... vidstabdetect     V->V       A.\n ... vidstabtransform  V->V       B.\n")
        self.assertEqual((finding.ok, finding.message), (True, "ffmpeg can steady shaky clips"))

    def test_missing_filter_is_named_and_no_failure(self) -> None:
        for filters, program, missing in (
            (" ... vidstabdetect     V->V       A.\n", "ffmpeg", "vidstabtransform"),
            ("", None, "vidstabdetect and vidstabtransform"),
        ):
            with self.subTest(missing=missing):
                finding = self.check(filters, program)
                self.assertEqual((finding.ok, finding.optional), (False, True))
                self.assertEqual(finding.message, f"ffmpeg has no {missing}")
                self.assertIn("ffmpeg-full", finding.fix)


class SpeechTests(unittest.TestCase):
    """Captions from a recording need one of two optional ways, so nothing here stops another engine."""

    def test_missing_package_comes_with_the_extra(self) -> None:
        with mock.patch("importlib.util.find_spec", return_value=None):
            finding = doctor.check_speech()
        self.assertFalse(finding.ok)
        self.assertTrue(finding.optional)
        self.assertIn("missing faster-whisper, huggingface_hub", finding.message)
        self.assertIn("[speech]", finding.fix)
        with mock.patch("importlib.util.find_spec"):
            self.assertTrue(doctor.check_speech().ok)

    def test_doctor_says_if_ffmpeg_has_the_whisper_filter(self) -> None:
        for output, ok, message in (
            ("Filter whisper\n  translate <boolean> ..F....A...\n", True, "found, with word times"),
            ("Filter whisper\n", False, "the whisper filter of this ffmpeg has no word times"),
            ("Unknown filter 'whisper'.\n", False, "this build of ffmpeg has no whisper filter"),
        ):
            run = mock.patch("subprocess.run", return_value=mock.Mock(stdout=output))
            with self.subTest(message), run, mock.patch("shutil.which"):
                finding = doctor.check_whisper_filter()
                self.assertEqual((finding.ok, finding.message), (ok, message))
                self.assertTrue(finding.optional)
        with mock.patch("shutil.which", return_value=None):
            self.assertIn("without ffmpeg", doctor.check_whisper_filter().message)


class EnvironmentTests(unittest.TestCase):
    def test_versions_of_python_ffmpeg_and_the_packages_are_printed(self) -> None:
        answer = mock.Mock(stdout="ffmpeg version 7.1.2-0+deb13u1 Copyright\n")
        listed = mock.patch("reelskit.doctor._listed", return_value={*doctor.FILTERS, *doctor.ENCODERS})
        with mock.patch("subprocess.run", return_value=answer), mock.patch("shutil.which"), listed:
            self.assertTrue(doctor.check_ffmpeg("linux").message.startswith("version 7.1.2-0+deb13u1 found"))
        found = mock.patch("reelskit.doctor.importlib.util.find_spec")
        with found, mock.patch("reelskit.doctor.importlib.metadata.version", return_value="9.9"):
            self.assertIn("numpy 9.9, scipy 9.9, playwright 9.9", doctor.check_packages().message)
        self.assertRegex(doctor.check_python("linux").message, r"^3\.\d+\.\d+\S* \(requires 3\.\d+\+\)$")

    def test_missing_packages_are_named_and_block_the_browser_check(self) -> None:
        with mock.patch("reelskit.doctor.importlib.util.find_spec", return_value=None):
            self.assertIn("numpy, scipy, playwright", doctor.check_packages().message)
            for system in SYSTEMS:
                self.assertFalse(doctor.check_chromium(system).ok)

    def test_motion_install_hint_matches_render_and_install_location(self) -> None:
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (root / "pyproject.toml").touch()
        self.enterContext(contextlib.chdir(root))
        self.enterContext(mock.patch("importlib.util.find_spec", return_value=None))
        for module, command in (
            (root / "src/reelskit/motion/render.py", 'python -m pip install -e ".[motion]"'),
            (root / "site-packages/reelskit/motion/render.py", 'python -m pip install "zawstudioReelsKit[motion]"'),
        ):
            with self.subTest(module=module), mock.patch.object(render, "__file__", str(module)):
                finding = doctor.check_packages()
                self.assertEqual(finding.fix, command)
                with self.assertRaises(MotionError) as error:
                    render._require_tools()
                self.assertEqual(str(error.exception), f"missing packages: numpy, scipy, playwright. Run: {command}")

    def test_motion_hint_resolves_the_checkout_path(self) -> None:
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (root / "pyproject.toml").touch()
        (root / "subdir").mkdir()
        self.enterContext(mock.patch.object(Path, "cwd", return_value=root / "subdir" / ".."))
        self.enterContext(mock.patch.object(render, "__file__", str(root / "src/reelskit/motion/render.py")))
        self.assertEqual(render.packages_fix(), 'python -m pip install -e ".[motion]"')
        self.assertEqual(render.packages_fix("scenes"), 'python -m pip install -e ".[scenes]"')

    def test_write_access_leaves_nothing_behind(self) -> None:
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.assertTrue(doctor.check_work_folder(root).ok)
        self.assertEqual(list(root.iterdir()), [])
        self.assertFalse(doctor.check_work_folder(root / "missing").ok)


class VerdictTests(unittest.TestCase):
    def verdict(self, *broken: str) -> tuple[int, str]:
        names = doctor.ENGINES["motion"]
        findings = [Finding(name, name not in broken, "state", f"repair {name}") for name in names]
        with (
            mock.patch.object(doctor, "examine", return_value=findings),
            contextlib.redirect_stdout(io.StringIO()) as output,
        ):
            return main(["doctor"]), output.getvalue()

    def test_every_part_works(self) -> None:
        code, output = self.verdict()
        self.assertEqual(code, 0)
        self.assertIn("[OK] ready engines: ffmpeg, motion", output)
        self.assertNotIn("Fix", output)

    def test_text_films_work_without_the_browser(self) -> None:
        code, output = self.verdict("chromium", "packages")
        self.assertEqual(code, 0)
        self.assertRegex(output, r"ready engines: ffmpeg\n")
        self.assertIn("Fix: repair chromium", output)

    def test_missing_optional_part_is_not_a_failure(self) -> None:
        missing = Finding("hyperframes", False, "not installed", "npm install", optional=True)
        parts = [Finding(name, True, "state") for name in doctor.ENGINES["motion"]]
        with (
            mock.patch.object(doctor, "examine", return_value=[*parts, missing]),
            contextlib.redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(main(["doctor"]), 0)
        self.assertIn(
            "[--] hyperframes: missing, not installed, optional\n       Install: npm install", output.getvalue()
        )
        self.assertNotIn("FAIL", output.getvalue())

    def test_no_engine_works_without_ffmpeg(self) -> None:
        code, output = self.verdict("ffmpeg")
        self.assertEqual(code, 1)
        self.assertIn("[FAIL] ready engines: none", output)


class FixTests(unittest.TestCase):
    MISSING: ClassVar[list[Finding]] = [
        Finding("ffmpeg", False, "not found", "advice"),
        Finding("chromium", False, "is not installed", "advice"),
    ]

    def run_fix(self, answer: str | None, returncode: int = 0, *options: str) -> tuple[int, mock.Mock, str]:
        out = io.StringIO()
        typed = mock.Mock(side_effect=EOFError) if answer is None else mock.Mock(return_value=answer)
        ran = mock.Mock(return_value=mock.Mock(returncode=returncode))
        with (
            mock.patch("reelskit.doctor.examine", return_value=self.MISSING),
            mock.patch("reelskit.doctor.system_name", return_value="darwin"),
            mock.patch("reelskit.doctor.importlib.util.find_spec"),
            mock.patch("reelskit.cli.quality.shutil.which", side_effect=lambda name: name),
            mock.patch("reelskit.cli.quality.subprocess.run", ran),
            mock.patch("builtins.input", typed),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(out),
        ):
            code = main(["doctor", "--fix", *options])
        return code, ran, out.getvalue()

    def test_nothing_is_installed_without_a_yes(self) -> None:
        for answer in ("", "n", None):
            with self.subTest(answer=answer):
                _, ran, out = self.run_fix(answer)
                ran.assert_not_called()
                self.assertIn("brew install ffmpeg-full", out)

    def test_json_output_cannot_answer_the_question(self) -> None:
        _, ran, out = self.run_fix("y", 0, "--json")
        ran.assert_not_called()
        self.assertIn("nothing was installed", out)

    def test_yes_runs_the_shown_commands(self) -> None:
        _, ran, _ = self.run_fix("y")
        commands = [call.args[0] for call in ran.call_args_list]
        self.assertEqual(commands[0], ["brew", "install", "ffmpeg-full"])
        self.assertEqual(commands[-1][1:], ["-m", "playwright", "install", "chromium"])
        self.assertEqual(len(commands), 3)

    def test_failed_step_stops_its_part_and_says_so(self) -> None:
        _, ran, out = self.run_fix("y", 3)
        self.assertEqual(ran.call_count, 2)
        self.assertIn("ended with code 3", out)

    def test_linux_is_not_offered_ffmpeg_for_an_optional_filter(self) -> None:
        findings = [Finding("zscale", False, "ffmpeg has no zscale", optional=True)]
        self.assertEqual(doctor.installs(findings, "linux"), [])
        self.assertEqual([step.part for step in doctor.installs(findings, "win32")], ["ffmpeg"])

    def test_every_optional_filter_has_a_row_with_its_use(self) -> None:
        with mock.patch("reelskit.doctor.shutil.which", return_value=None):
            rows = doctor.check_optional_filters("linux")
        self.assertEqual([row.name for row in rows], list(doctor.OPTIONAL_FILTERS))
        self.assertTrue(all(row.optional and not row.ok and row.allows for row in rows))


if __name__ == "__main__":
    unittest.main()
