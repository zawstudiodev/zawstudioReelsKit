import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelskit.download import DownloadError
from reelskit.project import open_fonts
from reelskit.project.assets import load_manifest, verify
from reelskit.project.open_fonts import Family, SavedFont
from stand_in_server import Answer, stand_in
from support import tiny_font, touch

FOLDER = "ofl/testsans"
METADATA = """
name: "Test Sans"
designer: "Ada \\"Test\\" Nowak, Someone Else"
license: "OFL"
fonts {
  name: "Test Sans"
  style: "normal"
  weight: 400
  filename: "TestSans[opsz,wght].ttf"
}
fonts {
  name: "Test Sans"
  style: "italic"
  weight: 400
  filename: "TestSans-Italic.ttf"
}
subsets: "latin"
axes {
  tag: "wght"
  min_value: 100.0
}
source {
  files {
    source_file: "OFL.txt"
  }
  branch: "main"
}
"""
UPRIGHT = "TestSans[opsz,wght].ttf"
ITALIC = "TestSans-Italic.ttf"


class OpenFontTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.assets = Path(self.enterContext(tempfile.TemporaryDirectory())) / "assets"
        self.folder = self.assets / "fonts/testsans"
        self.server = self.enterContext(stand_in())
        self.enterContext(mock.patch.object(open_fonts, "SITE", self.server.address))
        self.offer(
            {
                "METADATA.pb": METADATA.encode(),
                "OFL.txt": b"Copyright 2026 Ada Nowak",
                "TestSans%5Bopsz%2Cwght%5D.ttf": tiny_font("A"),
                ITALIC: tiny_font("B"),
            }
        )

    def offer(self, files: dict[str, bytes | Answer], folder: str = FOLDER) -> None:
        self.server.answers |= {f"/{folder}/{name}": content for name, content in files.items()}

    def add(self, **options: bool) -> list[SavedFont]:
        return open_fonts.add(open_fonts.find("Test Sans"), self.assets, **options)

    def saved_files(self) -> list[str]:
        return sorted(path.relative_to(self.assets).as_posix() for path in self.assets.rglob("*") if path.is_file())


class FindTests(OpenFontTestCase):
    def test_family_is_found_by_any_spelling_of_its_name(self) -> None:
        expected = Family("Test Sans", 'Ada "Test" Nowak, Someone Else', FOLDER, (UPRIGHT,), (ITALIC,))
        for name in ("Test Sans", "test sans", "TestSans", " Test-Sans "):
            with self.subTest(name):
                self.assertEqual(open_fonts.find(name), expected)
        self.assertEqual(expected.page, "https://github.com/google/fonts/tree/main/ofl/testsans")

    def test_author_can_be_written_with_the_numbers_of_the_bytes(self) -> None:
        for author in ("Łukasz Żółw", r"\305\201ukasz \305\273\303\263\305\202w"):
            self.offer({"METADATA.pb": METADATA.replace(r"Ada \"Test\" Nowak, Someone Else", author).encode()})
            with self.subTest(author):
                self.assertEqual(open_fonts.find("Test Sans").author, "Łukasz Żółw")

    def test_folder_tells_the_license(self) -> None:
        for folder, license_name in (
            ("apache/slab", "Apache License 2.0"),
            ("ufl/linux", "Ubuntu Font Licence 1.0"),
            ("ofl/sans", "SIL Open Font License 1.1"),
        ):
            self.offer({"METADATA.pb": METADATA.encode()}, folder)
            with self.subTest(folder):
                self.assertEqual(open_fonts.find(folder.partition("/")[2]).license.name, license_name)

    def test_unknown_name_is_explained(self) -> None:
        with self.assertRaisesRegex(ValueError, "no open font has the name 'Tset Sans', look for its exact name on"):
            open_fonts.find("Tset Sans")
        self.assertEqual(len(self.server.requests), 3)
        for name in ("", "../..", "ąę"):
            with self.subTest(name), self.assertRaisesRegex(ValueError, "no open font has the name"):
                open_fonts.find(name)
        self.assertEqual(len(self.server.requests), 3)

    def test_failure_of_the_server_is_not_an_unknown_name(self) -> None:
        self.offer({"METADATA.pb": Answer(status=503)})
        with self.assertRaisesRegex(DownloadError, "answered with status 503"):
            open_fonts.find("Test Sans")

    def test_file_name_cannot_lead_to_another_folder(self) -> None:
        for name in ("../../secret.ttf", "sub/font.ttf", "C:\\\\font.ttf", "font.exe", "/font.ttf", ""):
            self.offer({"METADATA.pb": METADATA.replace(ITALIC, name).encode()})
            with self.subTest(name), self.assertRaises(ValueError):
                open_fonts.find("Test Sans")

    def test_list_without_files_is_reported(self) -> None:
        for text in ("", 'name: "Test Sans"', "<html>an error page</html>", METADATA.replace("filename", "file")):
            self.offer({"METADATA.pb": text.encode()})
            with self.subTest(text), self.assertRaisesRegex(ValueError, "the list of font files in .* cannot be read"):
                open_fonts.find("Test Sans")


class AddTests(OpenFontTestCase):
    def test_font_its_license_and_its_entry_are_saved(self) -> None:
        saved = self.add()
        self.assertEqual(self.saved_files(), ["fonts/testsans/OFL.txt", f"fonts/testsans/{UPRIGHT}", "manifest.json"])
        self.assertEqual((self.folder / "OFL.txt").read_bytes(), b"Copyright 2026 Ada Nowak")
        record = load_manifest(self.assets)[0]
        self.assertEqual([item.record for item in saved], [record])
        self.assertEqual((record.kind, record.path), ("font", f"fonts/testsans/{UPRIGHT}"))
        self.assertEqual(
            (record.license, record.source), ("SIL Open Font License 1.1", open_fonts.find("Test Sans").page)
        )
        self.assertEqual(
            record.extra,
            {
                "title": "Test Sans",
                "author": 'Ada "Test" Nowak, Someone Else',
                "version": "",
                "license_file": "fonts/testsans/OFL.txt",
            },
        )
        self.assertEqual(verify(self.assets, [record]), [])

    def test_italic_files_come_only_when_they_are_wanted(self) -> None:
        self.add()
        self.assertNotIn(ITALIC, "".join(self.server.paths))
        self.assertEqual([item.record.path for item in self.add(italic=True)][1], f"fonts/testsans/{ITALIC}")
        self.assertEqual(len(load_manifest(self.assets)), 2)
        self.offer({"METADATA.pb": METADATA.replace('"normal"', '"italic"').encode()})
        self.assertEqual(len(self.add()), 2)

    def test_second_run_keeps_the_entry_and_what_a_person_added(self) -> None:
        self.add()
        manifest = self.assets / "manifest.json"
        text = manifest.read_text(encoding="utf-8")
        edited = text.replace('"title": "Test Sans"', '"title": "Test Sans", "note": "for Żółw"').replace(
            '"id": "', '"id": "my-'
        )
        manifest.write_text(edited, encoding="utf-8")
        before = load_manifest(self.assets)
        self.add()
        self.assertEqual(load_manifest(self.assets), before)

    def test_other_files_are_replaced_only_on_request(self) -> None:
        touch(self.folder / UPRIGHT, b"own work")
        with self.assertRaisesRegex(FileExistsError, "^testsans/ holds other content in .*ttf, add --replace$"):
            self.add()
        self.assertEqual((self.folder / UPRIGHT).read_bytes(), b"own work")
        self.assertEqual(self.saved_files(), [f"fonts/testsans/{UPRIGHT}"])
        self.add(overwrite=True)
        self.assertEqual((self.folder / UPRIGHT).read_bytes(), tiny_font("A"))

    def test_nothing_is_saved_when_a_file_does_not_come(self) -> None:
        for files, error in (
            ({"OFL.txt": Answer(status=404)}, DownloadError),
            ({"TestSans%5Bopsz%2Cwght%5D.ttf": Answer(b"half", promised=900)}, DownloadError),
            ({"TestSans%5Bopsz%2Cwght%5D.ttf": Answer(b"<html>an error page</html>")}, ValueError),
        ):
            answers = dict(self.server.answers)
            self.offer(dict(files))
            with self.subTest(files), self.assertRaises(error):
                self.add()
            self.assertEqual(self.saved_files(), [])
            self.assertEqual(list((self.assets / "fonts").iterdir()), [])
            self.server.answers = answers

    def test_broken_manifest_stops_before_the_first_download(self) -> None:
        touch(self.assets / "manifest.json", b"{")
        family = open_fonts.find("Test Sans")
        self.server.requests.clear()
        with self.assertRaises(ValueError):
            open_fonts.add(family, self.assets)
        self.assertEqual(self.server.requests, [])
