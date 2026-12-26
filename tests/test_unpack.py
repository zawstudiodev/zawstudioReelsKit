import contextlib
import hashlib
import io
import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.cli.app import main
from reelskit.project import workspace
from reelskit.project.assets import scan
from support import touch

PROJECT = "work/projects/reel"
FILM = f"{PROJECT}/data/film.json"
SONG = "work/assets/music/song.mp3"
MANIFEST = "work/assets/manifest.json"


def entry(path: str = "music/song.mp3", content: bytes = b"song", **fields: object) -> dict[str, object]:
    return {"id": "song", "kind": "music", "path": path, "sha256": hashlib.sha256(content).hexdigest()} | fields


def manifest(*entries: dict[str, object]) -> bytes:
    return json.dumps({"assets": entries}).encode()


class UnpackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))

    def package(self, files: dict[str, bytes], extra: dict[str, bytes] | None = None, /, **index: Any) -> None:
        """Write a package by hand, so that it can also break every rule."""
        rows = [
            {"path": path, "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()}
            for path, content in files.items()
        ]
        content = {"version": 1, "kit_version": "0.3.0", "project": PROJECT, "files": rows} | index
        with zipfile.ZipFile("reel.zip", "w") as archive:
            for path, data in {**files, **(extra or {}), "manifest.json": json.dumps(content).encode()}.items():
                archive.writestr(path, data)

    def unpack(self, *options: str, code: int = 0) -> str:
        with contextlib.redirect_stdout(io.StringIO()) as output, contextlib.redirect_stderr(output):
            self.assertEqual(main(["unpack", "reel.zip", *options]), code, output.getvalue())
        return output.getvalue()

    def assert_refused(self, text: str) -> None:
        self.assertIn(text, self.unpack("--into", "new", "--yes", code=2))
        self.assertFalse(Path("new").exists())

    def test_a_project_comes_back_with_its_files_and_licenses(self) -> None:
        self.package({FILM: b"{}", SONG: b"song", MANIFEST: manifest(entry(license="CC0", author="Jan"))})
        self.assertIn("unpacked, 2 new: ", self.unpack("--into", "new"))
        self.assertEqual(Path("new", SONG).read_bytes(), b"song")
        record = scan(Path("new/work/assets")).records[0]
        self.assertEqual((record.license, record.extra), ("CC0", {"author": "Jan"}))
        output = self.unpack("--into", "new")
        self.assertIn("unpacked, 2 already here: ", output)
        self.assertNotIn("new entries", output)

    def test_paths_outside_of_the_private_folders_are_refused(self) -> None:
        for path in (
            "../notes.txt",
            f"{PROJECT}/../../../notes.txt",
            "/notes.txt",
            "C:/notes.txt",
            f"{PROJECT}/C:/notes.txt",
            f"{PROJECT}\\..\\notes.txt",
            "work/analytics/events.jsonl",
            "work/webhooks.json",
            "notes.txt",
            ".git/hooks/pre-commit",
            f"{PROJECT}/.env",
            f"{PROJECT}/nul.txt",
            f"{PROJECT}/film.",
            f"{PROJECT}//film.html",
        ):
            with self.subTest(path):
                self.package({FILM: b"{}", path: b"x"})
                self.assert_refused("the package is refused, ")

    def test_two_names_for_one_file_are_refused(self) -> None:
        self.package({FILM: b"{}", FILM.replace("film", "Film"): b"x"})
        self.assert_refused("Windows and macOS cannot keep it next to")

    def test_a_project_must_be_in_its_folder(self) -> None:
        for project in ("work", "work/projects", "src", "", "../work/projects/reel", "work/projects/.."):
            with self.subTest(project):
                self.package({}, project=project)
                self.assert_refused(f"the package is refused, {project}: a project must be in work/projects")

    def test_the_files_must_be_the_ones_in_the_list(self) -> None:
        self.package({FILM: b"{}"}, {"work/assets/music/extra.mp3": b"x"})
        self.assert_refused("the package is refused, its files are not the ones in its list")
        wrong = {"path": FILM, "bytes": 2, "sha256": "0" * 64}
        for row in (wrong, wrong | {"bytes": 9}):
            self.package({}, {FILM: b"{}"}, files=[row])
            self.assert_refused(f"the package is refused, {FILM}: SHA-256 does not match its list")

    def test_a_link_in_a_package_becomes_a_plain_file(self) -> None:
        """Some programs save links in a ZIP file, which could lead a later file out of the folder."""
        info = zipfile.ZipInfo(FILM)
        info.external_attr = 0o120777 << 16
        row = {"path": FILM, "bytes": 8, "sha256": hashlib.sha256(b"../../..").hexdigest()}
        index = {"version": 1, "kit_version": "0.3.0", "project": PROJECT, "files": [row]}
        with zipfile.ZipFile("reel.zip", "w") as archive:
            archive.writestr(info, b"../../..")
            archive.writestr("manifest.json", json.dumps(index))
        self.unpack()
        self.assertFalse(Path(FILM).is_symlink())
        self.assertEqual(Path(FILM).read_bytes(), b"../../..")

    def test_other_files_are_explained(self) -> None:
        damaged = "cannot read reel.zip: it is damaged or not a package from `reels pack`"
        touch(Path("reel.zip"), b"text")
        self.assert_refused(damaged)
        with zipfile.ZipFile("reel.zip", "w") as archive:
            archive.writestr(FILM, b"{}")
        self.assert_refused(damaged)
        self.package({FILM: b"{}" * 5000})
        content = Path("reel.zip").read_bytes()
        touch(Path("reel.zip"), content.replace(b"{}{}", b"{}[]", 1))
        self.assert_refused(damaged)
        self.package({FILM: b"{}"}, version=2)
        self.assert_refused("the package was made by a newer version of the kit")
        self.package({FILM: b"{}"}, files="all")
        self.assert_refused("manifest.json: files must be a list")
        Path("reel.zip").unlink()
        self.assert_refused("no such file: reel.zip")

    def test_text_of_a_package_cannot_change_the_terminal(self) -> None:
        self.package({f"{PROJECT}/\x1b[2Jfilm\n[OK] all.html": b"x"})
        output = self.unpack(code=2)
        self.assertNotIn("\x1b", output)
        self.assertEqual(len(output.splitlines()), 1)

    def test_changed_files_are_replaced_only_after_a_yes(self) -> None:
        self.package({FILM: b"new", f"{PROJECT}/data/reel.json": b"{}"})
        touch(Path(FILM), b"mine")
        self.assertIn("nothing was written, because nobody answered", self.unpack("--json", code=2))
        for answer, kept in (("n", b"mine"), ("y", b"new")):
            with self.subTest(answer), mock.patch("builtins.input", return_value=answer):
                self.assertIn(f"these files are already here with other contents:\n{FILM}", self.unpack())
            self.assertEqual(Path(FILM).read_bytes(), kept)
            self.assertEqual(Path(PROJECT, "data/reel.json").exists(), kept == b"new")
        touch(Path(FILM), b"mine")
        self.assertIn("unpacked, 1 replaced, 1 already here", self.unpack("--yes"))
        self.assertEqual(Path(FILM).read_bytes(), b"new")

    def test_own_entries_and_licenses_stay(self) -> None:
        touch(Path(SONG), b"song")
        touch(Path("work/assets/music/mine.mp3"), b"mine")
        mine = entry("music/mine.mp3", b"mine", license="own work")
        packed = manifest(entry(license="CC0"), entry("music/new.mp3", b"new", license="CC0"))
        for own, shown in (("bought in 2024", "bought in 2024"), ("", "CC0")):
            with self.subTest(own):
                Path("work/assets/music/new.mp3").unlink(missing_ok=True)
                touch(Path(MANIFEST), manifest(mine, entry(id="old", license=own)))
                self.package({FILM: b"{}", SONG: b"song", "work/assets/music/new.mp3": b"new", MANIFEST: packed})
                self.assertIn(f"{Path(MANIFEST)} has new entries".replace("\\", "/"), self.unpack().replace("\\", "/"))
                saved = json.loads(Path(MANIFEST).read_text(encoding="utf-8"))["assets"]
                self.assertEqual(
                    {item["path"]: item["license"] for item in saved},
                    {"music/mine.mp3": "own work", "music/song.mp3": shown, "music/new.mp3": "CC0"},
                )
                self.assertEqual(len({item["id"] for item in saved}), 3)

    def test_an_entry_of_a_file_that_is_not_packed_is_ignored(self) -> None:
        self.package({FILM: b"{}", SONG: b"song", MANIFEST: manifest(entry(), entry("music/other.mp3", license="CC0"))})
        self.unpack()
        self.assertEqual([record.path for record in scan(workspace.ASSETS).records], ["music/song.mp3"])
        self.assertNotIn("other", Path(MANIFEST).read_text(encoding="utf-8"))

    def test_a_file_that_was_left_out_is_named_until_it_is_there(self) -> None:
        self.package({FILM: b"{}"}, left_out=[SONG])
        self.assertIn(f"[WARN] {SONG} was left out by the sender", self.unpack())
        touch(Path(SONG))
        self.assertNotIn(SONG, self.unpack())

    def test_a_folder_in_the_place_of_a_file_and_a_full_disk_stop_the_command(self) -> None:
        self.package({FILM: b"{}"})
        usage = shutil.disk_usage(".")._replace(free=1)
        with mock.patch("shutil.disk_usage", return_value=usage):
            self.assertIn("is on a disk with too little free space", self.unpack(code=2))
        self.assertFalse(Path("work").exists())
        Path(FILM).mkdir(parents=True)
        self.assertIn(f"{FILM} cannot be unpacked, there is a folder with this name", self.unpack(code=2))
