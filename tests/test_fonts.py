from __future__ import annotations

import json
import struct
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401
from reelskit.project import assets, font_check, fonts

METADATA = b'name: "Demo"\nfonts {\n  filename: "Demo[wght].ttf"\n}\n'


def font_bytes(characters: str) -> bytes:
    """Build the smallest font that has these characters and a version."""
    codes = sorted({ord(char) for char in characters})
    groups = b"".join(struct.pack(">3L", code, code, number) for number, code in enumerate(codes, start=1))
    subtable = struct.pack(">HHLLL", 12, 0, 16 + len(groups), 0, len(codes)) + groups
    cmap = struct.pack(">HHHHL", 0, 1, 3, 10, 12) + subtable
    version = "Version 2.5".encode("utf-16-be")
    name = struct.pack(">HHH", 0, 1, 18) + struct.pack(">6H", 3, 1, 0x409, 5, len(version), 0) + version
    tables = {b"cmap": cmap, b"name": name}
    offset, records, body = 12 + 16 * len(tables), b"", b""
    for tag, data in tables.items():
        records += struct.pack(">4s3L", tag, 0, offset + len(body), len(data))
        body += data
    return struct.pack(">IHHHH", 0x00010000, len(tables), 0, 0, 0) + records + body


class OpenFontTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.files = {
            "METADATA.pb": METADATA,
            "Demo%5Bwght%5D.ttf": font_bytes(fonts.LANGUAGES["English"] + fonts.POLISH),
            "OFL.txt": b"SIL Open Font License",
        }

    def fetch(self, url: str) -> bytes | None:
        kind, family, file = url.rsplit("/", 3)[1:]
        return self.files.get(file) if (kind, family) == ("ofl", "demo") else None

    def test_a_font_arrives_with_its_license_version_and_entries(self) -> None:
        added = fonts.add(self.root, "Demo", self.fetch)
        self.assertEqual(sorted(file.name for file in added.folder.iterdir()), ["Demo-wght.ttf", "OFL.txt"])
        records = assets.load_manifest(self.root)
        self.assertEqual({record.license for record in records}, {"SIL Open Font License 1.1"})
        self.assertEqual(records[0].extra["version"], "Version 2.5")
        self.assertTrue(records[0].source.startswith(fonts.REPOSITORY))
        self.assertEqual(assets.verify(self.root, records), [])
        self.assertEqual(len(assets.scan(self.root).records), 2)
        self.assertEqual(added.polish_missing, [])
        self.assertEqual(added.languages, ["English", "Polish"])

    def test_missing_polish_letters_are_named(self) -> None:
        self.files["Demo%5Bwght%5D.ttf"] = font_bytes(fonts.LANGUAGES["English"])
        added = fonts.add(self.root, "Demo", self.fetch)
        self.assertEqual(added.polish_missing, list(fonts.POLISH))

    def test_nothing_is_added_without_a_license_or_for_a_wrong_name(self) -> None:
        del self.files["OFL.txt"]
        with self.assertRaisesRegex(RuntimeError, "OFL.txt is missing"):
            fonts.add(self.root, "Demo", self.fetch)
        for name, error in (("../demo", ValueError), ("Unknown", ValueError)):
            with self.subTest(name), self.assertRaises(error):
                fonts.add(self.root, name, self.fetch)
        self.assertEqual(list(self.root.rglob("*.ttf")), [])

    def test_a_character_that_the_font_lacks_is_reported_with_its_file(self) -> None:
        project = self.root / "film-project"
        (project / "data").mkdir(parents=True)
        (project / "film").mkdir()
        (project / "data" / "captions.json").write_text(json.dumps({"captions": [{"text": "Zaż"}]}), "utf-8")
        (project / "data" / "reel.json").write_text(json.dumps({"description": "Ω"}), "utf-8")
        (project / "film" / "film.js").write_text("// ß\nconst title = 'Za';\n", "utf-8")
        (self.root / "demo.ttf").write_bytes(font_bytes("".join(map(chr, range(32, 127)))))
        found = font_check.problems(project, self.root, ["demo.ttf"])
        self.assertEqual(len(found), 1)
        self.assertIn("ż (U+017C)", found[0])
        self.assertIn("data/captions.json", found[0])


if __name__ == "__main__":
    unittest.main()
