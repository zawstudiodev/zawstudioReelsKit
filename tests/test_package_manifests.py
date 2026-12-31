from __future__ import annotations

import json
import sys
import unittest

from reelskit.work_folder import work_folder
from support import ROOT

sys.path.insert(0, str(ROOT / "scripts"))

import package_manifests


class PackageManifestTests(unittest.TestCase):
    def test_script_writes_both_files_of_a_version(self) -> None:
        with work_folder() as root:
            formula, manifest = package_manifests.write("1.2.3", "a" * 64, "b" * 64, root)
            self.assertIn(f'sha256 "{"a" * 64}"', formula.read_text(encoding="utf-8"))
            content = json.loads(manifest.read_text(encoding="utf-8"))
        self.assertEqual((content["version"], content["hash"]), ("1.2.3", "b" * 64))
        self.assertEqual(content["depends"], ["ffmpeg", "python"])

    def test_archives_of_a_trial_can_come_from_this_computer(self) -> None:
        with work_folder() as root:
            formula, manifest = package_manifests.write("1.2.3", "a" * 64, "b" * 64, root, "http://127.0.0.1:8000")
            self.assertIn('url "http://127.0.0.1:8000/v1.2.3.tar.gz"', formula.read_text(encoding="utf-8"))
            content = json.loads(manifest.read_text(encoding="utf-8"))
        self.assertEqual(content["url"], "http://127.0.0.1:8000/v1.2.3.zip")

    def test_wrong_version_writes_nothing(self) -> None:
        with work_folder() as root:
            with self.assertRaises(ValueError):
                package_manifests.write("v1", "", "", root)
            self.assertFalse((root / "packaging").exists())

    def test_committed_files_come_from_the_script(self) -> None:
        content = json.loads((ROOT / package_manifests.MANIFEST).read_text(encoding="utf-8"))
        version = content["version"]
        formula = (ROOT / package_manifests.FORMULA).read_text(encoding="utf-8")
        sha256 = formula.split('sha256 "')[1].split('"')[0]
        self.assertEqual(formula, package_manifests.formula(version, sha256))
        self.assertEqual(content, json.loads(package_manifests.manifest(version, content["hash"])))


if __name__ == "__main__":
    unittest.main()
