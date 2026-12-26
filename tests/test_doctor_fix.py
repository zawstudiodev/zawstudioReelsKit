import subprocess
import sys
import unittest
from unittest import mock

from reelskit import doctor_fix, packaged
from reelskit.doctor_fix import WINGET_HAS_IT, InstallError, as_text, commands, missing_installer, run, unattended


def installed(*names: str) -> mock._patch[mock.Mock]:
    """Let only these programs be in PATH."""
    return mock.patch("shutil.which", side_effect=lambda name: f"/bin/{name}" if name in names else None)


class CommandTests(unittest.TestCase):
    def test_ffmpeg_comes_from_the_installer_of_each_system(self) -> None:
        with installed("sudo"):
            self.assertEqual(commands("ffmpeg", "win32"), [["winget", "install", "Gyan.FFmpeg"]])
            update, get = commands("ffmpeg", "linux")
            install, link = commands("ffmpeg", "darwin")
        self.assertEqual((update, get), (["sudo", "apt", "update"], ["sudo", "apt", "install", "ffmpeg"]))
        self.assertEqual(install, ["brew", "install", "ffmpeg-full"])
        self.assertEqual(link, ["brew", "link", "--overwrite", "--force", "ffmpeg-full"])

    def test_a_system_without_sudo_runs_apt_itself(self) -> None:
        with installed("apt"):
            self.assertEqual(commands("ffmpeg", "linux"), [["apt", "update"], ["apt", "install", "ffmpeg"]])

    def test_installer_does_not_wait_for_an_answer_without_a_person(self) -> None:
        self.assertEqual(unattended(["sudo", "apt", "install", "ffmpeg"]), ["sudo", "apt", "install", "ffmpeg", "-y"])
        winget = unattended(["winget", "install", "Gyan.FFmpeg"])
        self.assertIn("--accept-package-agreements", winget)
        self.assertIn("--disable-interactivity", winget)
        for command in (["sudo", "apt", "update"], ["brew", "install", "ffmpeg-full"], [sys.executable, "-m", "pip"]):
            self.assertEqual(unattended(command), command)

    def test_chromium_comes_from_the_playwright_of_this_python(self) -> None:
        self.assertEqual(commands("chromium", "win32"), [[sys.executable, "-m", "playwright", "install", "chromium"]])
        self.assertIn("--with-deps", commands("chromium", "linux")[0])

    def test_packages_go_to_this_python_also_without_pip(self) -> None:
        advice = 'python -m pip install "kit[motion]"'
        with mock.patch.object(doctor_fix, "packages_fix", return_value=advice):
            with mock.patch("importlib.util.find_spec"):
                self.assertEqual(
                    commands("packages", "linux"), [[sys.executable, "-m", "pip", "install", "kit[motion]"]]
                )
            with mock.patch("importlib.util.find_spec", return_value=None):
                expected = ["uv", "pip", "install", "--python", sys.executable, "kit[motion]"]
                self.assertEqual(commands("packages", "linux"), [expected])

    def test_packages_of_a_tool_go_to_its_own_environment(self) -> None:
        add = ["reelskit[motion]"]
        with mock.patch.object(doctor_fix, "packages_fix", return_value='uv tool install "reelskit[motion]"'):
            for manager, pip, expected in (
                ("uv", None, ["uv", "pip", "install", "--python", sys.executable, *add]),
                ("pipx", mock.Mock(), [sys.executable, "-m", "pip", "install", *add]),
                ("uvx", None, ["uv", "tool", "install", *add]),
            ):
                with (
                    self.subTest(manager=manager),
                    mock.patch.object(packaged, "manager", return_value=manager),
                    mock.patch("importlib.util.find_spec", return_value=pip),
                ):
                    self.assertEqual(commands("packages", "linux"), [expected])

    def test_shown_command_can_be_copied(self) -> None:
        for system, quoted in (("win32", '"a b" -m pip'), ("linux", "'a b' -m pip")):
            with self.subTest(system=system), mock.patch.object(sys, "platform", system):
                self.assertEqual(as_text(["a b", "-m", "pip"]), quoted)

    def test_missing_installer_is_named_behind_sudo(self) -> None:
        with installed("sudo"):
            self.assertEqual(missing_installer(["sudo", "apt", "install", "ffmpeg"]), "apt")
            self.assertEqual(missing_installer(["winget", "install", "x"]), "winget")
        with installed("sudo", "apt"):
            self.assertEqual(missing_installer(["sudo", "apt", "install", "ffmpeg"]), "")

    def test_every_installer_has_another_way(self) -> None:
        with installed(), mock.patch("importlib.util.find_spec", return_value=None):
            for part in ("ffmpeg", "packages"):
                for system in ("win32", "darwin", "linux"):
                    for command in commands(part, system):
                        self.assertIn(missing_installer(command), doctor_fix.OTHER_WAYS)


class RunTests(unittest.TestCase):
    def test_a_real_program_runs_and_its_failure_is_named(self) -> None:
        run([sys.executable, "-c", "pass"])
        with self.assertRaisesRegex(InstallError, "ended with code 3, so no other command was started: .*exit"):
            run([sys.executable, "-c", "raise SystemExit(3)", "exit"])

    def test_program_that_winget_has_already_installed_is_no_failure(self) -> None:
        for code in WINGET_HAS_IT:
            with mock.patch("subprocess.run", return_value=subprocess.CompletedProcess([], code)):
                run(["winget", "install", "Gyan.FFmpeg"])
                with self.assertRaises(InstallError):
                    run(["brew", "install", "ffmpeg-full"])


if __name__ == "__main__":
    unittest.main()
