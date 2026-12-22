import tempfile
import unittest
from pathlib import Path

from reelskit.project.assets import (
    AssetRecord,
    load_manifest,
    safe_relative_path,
    save_manifest,
    scan,
    verify,
)
from support import touch


class AssetTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.font = touch(self.root / "fonts" / "a.ttf")

    def test_path_traversal_is_rejected(self) -> None:
        for path in ("../secret.ttf", "/etc/passwd", "C:/x.ttf", "a/../../b"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                safe_relative_path(path)

    def test_missing_license_and_changed_file_are_reported(self) -> None:
        problems = "\n".join(verify(self.root, [AssetRecord("font-a", "font", "fonts/a.ttf", "0" * 64)]))
        self.assertIn("missing license", problems)
        self.assertIn("SHA-256 does not match", problems)

    def test_scan_keeps_metadata_from_the_manifest(self) -> None:
        save_manifest(self.root, [AssetRecord("mine", "font", "fonts/a.ttf", "0" * 64, license="OFL-1.1")])
        records = scan(self.root)
        self.assertEqual((records[0].id, records[0].license), ("mine", "OFL-1.1"))
        self.assertEqual(verify(self.root, records), [])

    def test_missing_files_are_optional_in_clean_clones(self) -> None:
        save_manifest(self.root, [AssetRecord("mine", "font", "fonts/a.ttf", "0" * 64, license="OFL-1.1")])
        records = scan(self.root)
        self.font.unlink()
        self.assertEqual(verify(self.root, records), ["mine: missing file fonts/a.ttf"])
        self.assertEqual(verify(self.root, records, require_files=False), [])

    def test_manifest_round_trip(self) -> None:
        records = [AssetRecord("copy-1", "copy", "copy/a.txt", "f" * 64, tags=("hook",))]
        save_manifest(self.root, records)
        self.assertEqual(load_manifest(self.root), records)


if __name__ == "__main__":
    unittest.main()
