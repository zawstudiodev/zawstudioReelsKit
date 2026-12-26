import contextlib
import importlib.metadata
import io
import platform
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelskit import __version__, doctor
from reelskit.cli.app import main
from reelskit.doctor import Finding
from reelskit.motion import render
from reelskit.motion.camera import MotionError

SYSTEMS = ("win32", "darwin", "linux")
FILTER_LIST = " T.. drawtext          V->V       Draw text.\n ... loudnorm          A->A       EBU R128.\n"
TMIX = " TSC tmix              V->V       Mix frames.\n"
ENCODER_LIST = " V....D libx264              H.264\n A....D aac                  AAC\n"
BUILD = "ffmpeg version 7.1.5-0+deb13u1 Copyright (c) 2000-2025 the FFmpeg developers\n"


class FfmpegTests(unittest.TestCase):
    def check(self, filters: str, system: str = "linux", build: str = BUILD) -> Finding:
        answers = {"-filters": filters, "-encoders": ENCODER_LIST, "-version": build}

        def run(command: list[str], **_: object) -> mock.Mock:
            return mock.Mock(stdout=answers[command[-1]])

        with mock.patch("reelskit.doctor.subprocess.run", run), mock.patch("shutil.which"):
            return doctor.check_ffmpeg(system)

    def test_complete_build_is_accepted(self) -> None:
        finding = self.check(FILTER_LIST + TMIX)
        self.assertTrue(finding.ok)
        self.assertEqual(finding.message, "version 7.1.5-0+deb13u1 has every needed filter and encoder")

    def test_build_that_does_not_name_its_version(self) -> None:
        self.assertIn("unknown version has every", self.check(FILTER_LIST + TMIX, build="").message)

    def test_missing_filter_is_named(self) -> None:
        finding = self.check(FILTER_LIST, "darwin")
        self.assertFalse(finding.ok)
        self.assertEqual(finding.message, "version 7.1.5-0+deb13u1 has no tmix")
        self.assertIn("ffmpeg-full", finding.fix)

    def test_missing_program_gives_the_command_for_each_system(self) -> None:
        for system, program in zip(SYSTEMS, ("winget", "brew", "apt"), strict=True):
            with self.subTest(system=system), mock.patch("reelskit.doctor.shutil.which", return_value=None):
                finding = doctor.check_ffmpeg(system)
                self.assertFalse(finding.ok)
                self.assertIn("ffmpeg and ffprobe not found", finding.message)
                self.assertIn(program, finding.fix)


class EnvironmentTests(unittest.TestCase):
    def test_versions_of_the_kit_and_python_are_named(self) -> None:
        self.assertEqual(doctor.check_kit().message, f"version {__version__}")
        self.assertTrue(doctor.check_python("linux").message.startswith(f"{platform.python_version()} "))

    def test_versions_of_the_packages_are_named(self) -> None:
        versions = {"numpy": "2.5.5", "playwright": "1.66.1"}

        def version(name: str) -> str:
            if name not in versions:
                raise importlib.metadata.PackageNotFoundError(name)
            return versions[name]

        with (
            mock.patch("reelskit.doctor.importlib.util.find_spec"),
            mock.patch("reelskit.doctor.importlib.metadata.version", version),
        ):
            finding = doctor.check_packages()
        self.assertTrue(finding.ok)
        self.assertEqual(finding.message, "numpy 2.5.5, scipy, playwright 1.66.1")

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
            (root / "site-packages/reelskit/motion/render.py", 'python -m pip install "reelskit[motion]"'),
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
        self.assertIn("[--] hyperframes: not installed, optional\n       Install: npm install", output.getvalue())
        self.assertNotIn("FAIL", output.getvalue())

    def test_no_engine_works_without_ffmpeg(self) -> None:
        code, output = self.verdict("ffmpeg")
        self.assertEqual(code, 1)
        self.assertIn("[FAIL] ready engines: none", output)


if __name__ == "__main__":
    unittest.main()
