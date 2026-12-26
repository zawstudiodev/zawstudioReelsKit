import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from support import ROOT, load_script, touch

package_managers = load_script("package_managers")

FFMPEG = {"reelskit.rb": '"ffmpeg-full"', "reelskit.json": '"depends": "ffmpeg"', "installer.yaml": "Gyan.FFmpeg"}


def package(name: str, direct: bool = False) -> dict[str, Any]:
    archive = {"hashes": {"sha256": hashlib.sha256(name.encode()).hexdigest()}}
    download = {"url": f"https://files.pythonhosted.org/{name}-1.0-py3-none-any.whl", "archive_info": archive}
    return {"metadata": {"name": name}, "download_info": download, "is_direct": direct}


REPORT = json.dumps(
    {"install": [package("reelskit", True), package("playwright"), package("numpy"), package("greenlet")]}
)


class PackageManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        touch(self.root / "reelskit-1.2.3-py3-none-any.whl", b"wheel")
        touch(self.root / "reelskit-1.2.3-windows-x64.zip", b"archive")
        self.enterContext(mock.patch.object(package_managers, "resolve", return_value=REPORT))

    def files(self, *options: str) -> dict[str, str]:
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(package_managers.main([str(self.root), *options]), 0)
        paths = [Path(line) for line in output.getvalue().splitlines()]
        return {path.name: path.read_text(encoding="utf-8") for path in paths}

    def test_every_template_gets_the_version_and_the_checksums(self) -> None:
        files = self.files()
        self.assertEqual(set(files), {path.name for path in (ROOT / "installers").iterdir()})
        for name, text in files.items():
            with self.subTest(name=name):
                self.assertIn("1.2.3", text)
                self.assertNotRegex(text, r"\$\w+_|\$version|\$resources|\$\$")
        address = "https://github.com/zawstudiodev/zawstudioReelsKit/releases/download/v1.2.3"
        scoop = json.loads(files["reelskit.json"])["architecture"]["64bit"]
        self.assertEqual(scoop["url"], f"{address}/reelskit-1.2.3-windows-x64.zip")
        self.assertEqual(scoop["hash"], hashlib.sha256(b"archive").hexdigest())
        self.assertIn(f"InstallerSha256: {scoop['hash']}", files["ZAWStudio.ReelsKit.installer.yaml"])
        self.assertIn(f'url "{address}/reelskit-1.2.3-py3-none-any.whl"', files["reelskit.rb"])
        self.assertIn(f'sha256 "{hashlib.sha256(b"wheel").hexdigest()}"', files["reelskit.rb"])

    def test_ffmpeg_is_a_dependency_everywhere(self) -> None:
        files = self.files()
        for ending, name in FFMPEG.items():
            with self.subTest(ending=ending):
                self.assertIn(name, next(text for file, text in files.items() if file.endswith(ending)))

    def test_homebrew_gets_only_the_packages_that_it_does_not_have(self) -> None:
        formula = self.files()["reelskit.rb"]
        self.assertEqual(
            [line.split('"')[1] for line in formula.splitlines() if "resource " in line], ["greenlet", "playwright"]
        )
        self.assertIn(hashlib.sha256(b"playwright").hexdigest(), formula)
        self.assertIn('depends_on "numpy"', formula)
        self.assertIn(":$PATH", formula)

    def test_another_address_and_folder(self) -> None:
        files = self.files("--address", "http://127.0.0.1:8765/1.2.3", "--out", str(self.root / "out"))
        self.assertIn('url "http://127.0.0.1:8765/1.2.3/reelskit-1.2.3-py3-none-any.whl"', files["reelskit.rb"])
        self.assertTrue((self.root / "out" / "reelskit.json").is_file())
        self.assertFalse((self.root / "reelskit.json").exists())

    def test_folder_without_the_built_files_is_refused(self) -> None:
        (self.root / "reelskit-1.2.3-windows-x64.zip").unlink()
        with self.assertRaisesRegex(SystemExit, "windows-x64.zip, but it holds 0"):
            package_managers.main([str(self.root)])


if __name__ == "__main__":
    unittest.main()
