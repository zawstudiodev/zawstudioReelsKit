import contextlib
import io
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from reelskit.packaged import RECEIPTS
from support import load_script, touch

windows_package = load_script("windows_package")

LAUNCHER = b"MZ launcher of pip"


def python_archive() -> bytes:
    content = io.BytesIO()
    with zipfile.ZipFile(content, "w") as archive:
        archive.writestr("python.exe", b"MZ python")
        archive.writestr("python314._pth", "python314.zip\n.\n#import site\n")
    return content.getvalue()


def install(command: list[str], check: bool) -> None:
    """Stand in for pip: save the packages into the folder of the option ``--target``."""
    site = Path(command[command.index("--target") + 1])
    touch(site / "pip/_vendor/distlib/t64.exe", LAUNCHER)
    touch(site / "reelskit/__init__.py", b"NAME = 'reelskit'\n")
    touch(site / "reelskit-1.2.3.dist-info/direct_url.json", b'{"url": "file:///home/somebody/reelskit.whl"}')
    touch(site / "bin/reels", b"#!/home/somebody/python\n")


class WindowsPackageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.wheel = touch(self.root / "reelskit-1.2.3-py3-none-any.whl")
        self.enterContext(mock.patch.object(windows_package, "download_python", python_archive))
        self.pip = self.enterContext(mock.patch.object(subprocess, "run", side_effect=install))

    def test_only_the_command_lies_where_winget_adds_a_folder_to_path(self) -> None:
        archive = windows_package.build(self.wheel)
        self.assertEqual(archive.name, "reelskit-1.2.3-windows-x64.zip")
        with zipfile.ZipFile(archive) as packed:
            names = packed.namelist()
            self.assertEqual([name for name in names if "/" not in name], ["reels.exe"])
            self.assertIn(f"python/{RECEIPTS['bundle']}", names)
            self.assertEqual(
                packed.read("python/python314._pth").split()[-3:], [b"Lib/site-packages", b"import", b"site"]
            )

    def test_command_starts_the_python_next_to_it(self) -> None:
        with zipfile.ZipFile(windows_package.build(self.wheel)) as packed:
            program = packed.read("reels.exe")
        self.assertTrue(program.startswith(LAUNCHER + b"#!<launcher_dir>\\python\\python.exe\r\n"))
        with zipfile.ZipFile(io.BytesIO(program)) as code:
            self.assertIn(b"from reelskit.cli.app import main", code.read("__main__.py"))

    def test_code_is_compiled_and_no_file_names_the_computer_that_built_it(self) -> None:
        with zipfile.ZipFile(windows_package.build(self.wheel)) as packed:
            compiled = [name for name in packed.namelist() if name.endswith(".pyc")]
            self.assertIn("python/Lib/site-packages/reelskit/__pycache__/__init__.cpython-314.pyc", compiled)
            for name in packed.namelist():
                content = packed.read(name)
                self.assertNotIn(b"somebody", content, name)
                self.assertNotIn(tempfile.gettempdir().encode(), content, name)

    def test_same_files_give_the_same_checksum(self) -> None:
        first = windows_package.build(self.wheel).read_bytes()
        self.assertEqual(windows_package.build(self.wheel).read_bytes(), first)

    def test_pip_takes_files_for_windows_on_every_system(self) -> None:
        windows_package.build(self.wheel)
        command = self.pip.call_args.args[0]
        self.assertEqual(command[command.index("--platform") + 1], "win_amd64")
        self.assertIn(f"{self.wheel}[motion]", command)

    def test_other_files_are_refused(self) -> None:
        for name in ("numpy-2.3.0-cp314-win_amd64.whl", "reelskit-1.2.3.tar.gz"):
            with self.subTest(name=name), self.assertRaisesRegex(SystemExit, "is not a wheel of the kit"):
                windows_package.build(touch(self.root / name))
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(windows_package.main([str(self.root / "missing.whl")]), 2)


class DownloadTests(unittest.TestCase):
    def test_changed_python_is_refused(self) -> None:
        with (
            mock.patch("urllib.request.urlopen", return_value=io.BytesIO(b"another file")),
            self.assertRaisesRegex(SystemExit, "is not the file with the SHA-256"),
        ):
            windows_package.download_python()


if __name__ == "__main__":
    unittest.main()
