import contextlib
import hashlib
import io
import json
import struct
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

from reelskit.cli.app import main
from reelskit.project import assets, pack


def chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


PICTURE = (
    b"\x89PNG\r\n\x1a\n"
    + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
    + chunk(b"tEXt", b"parameters\0secret words\nSteps: 1, Seed: 5, Model: m")
    + chunk(b"IDAT", zlib.compress(b"\0\xff\0\0"))
    + chunk(b"IEND", b"")
)
PROJECT = "work/projects/demo"


def run(*arguments: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = main(list(arguments))
    return code, out.getvalue()


def write(path: str, content: str | bytes) -> None:
    file = Path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(content.encode() if isinstance(content, str) else content)


def crafted(name: str, files: dict[str, bytes], listed: dict[str, bytes] | None = None, link: str = "") -> Path:
    listed = files if listed is None else listed
    entries = [
        {"path": path, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()} for path, data in listed.items()
    ]
    index = {"format": 1, "project": PROJECT, "files": entries, "manifests": []}
    with zipfile.ZipFile(name, "w") as archive:
        archive.writestr(pack.INDEX, json.dumps(index))
        for path, data in files.items():
            info = zipfile.ZipInfo(path)
            if path == link:
                info.external_attr = 0o120777 << 16
            archive.writestr(info, data)
    return Path(name)


class Folders(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.first, self.second = Path(folder.name, "first").resolve(), Path(folder.name, "second").resolve()
        self.first.mkdir()
        self.second.mkdir()
        self.enterContext(contextlib.chdir(self.first))


class PackTests(Folders):
    def setUp(self) -> None:
        super().setUp()
        write(f"{PROJECT}/brief.md", "brief")
        write(f"{PROJECT}/data/film.json", json.dumps({"page": f"{PROJECT}/film/index.html"}))
        write(f"{PROJECT}/film/index.html", '<img src="../../../assets/photos/pic.png">')
        for name in (".env", "cookies.txt", "server.key", "notes.bak", "out/demo.mp4"):
            write(f"{PROJECT}/{name}", "private")
        write("work/analytics/events.jsonl", "{}")
        write("pic.png", PICTURE)
        write("unused.png", PICTURE + b" ")
        root = Path("work/assets")
        assets.add(root, Path("pic.png"), "photo", "CC0")
        assets.add(root, Path("unused.png"), "photo", "CC0")

    def test_only_used_files_go_in_and_private_ones_stay(self) -> None:
        code, text = run("pack", PROJECT, "--yes")
        self.assertEqual(code, 0, text)
        with zipfile.ZipFile("work/packs/demo.reelpack.zip") as archive:
            names = set(archive.namelist())
            index = json.loads(archive.read(pack.INDEX))
            picture = archive.read("work/assets/photos/pic.png")
        expected = {f"{PROJECT}/brief.md", f"{PROJECT}/data/film.json", f"{PROJECT}/film/index.html"}
        self.assertEqual(names, expected | {"work/assets/photos/pic.png", pack.INDEX})
        self.assertNotIn(b"secret words", picture)
        self.assertNotIn("secret words", json.dumps(index))
        entry = index["manifests"][0]["assets"][0]
        self.assertEqual((entry["path"], entry["seed"]), ("photos/pic.png", "5"))
        self.assertEqual(entry["sha256"], hashlib.sha256(picture).hexdigest())
        for name in ("cookies.txt", "server.key", "notes.bak"):
            self.assertIn(f"left out {PROJECT}/{name}", text)

    def test_linked_file_stays_out(self) -> None:
        write("secret/credentials", "key")
        write(f"{PROJECT}/data/reel.json", "{}")
        link = Path(PROJECT, "film/notes.txt")
        link.parent.mkdir(parents=True, exist_ok=True)
        try:
            link.symlink_to(Path("secret/credentials").resolve())
        except OSError:
            self.skipTest("this system does not let the test make links")
        planned = pack.plan(Path(PROJECT), Path.cwd())
        self.assertNotIn(f"{PROJECT}/film/notes.txt", [item.path for item in planned.items])
        self.assertIn(f"{PROJECT}/film/notes.txt", dict(planned.left_out))

    def test_round_trip_keeps_files_that_differ(self) -> None:
        self.assertEqual(run("pack", PROJECT, "--yes")[0], 0)
        file = str(self.first / "work/packs/demo.reelpack.zip")
        with contextlib.chdir(self.second):
            code, text = run("unpack", file, "--yes")
            self.assertEqual(code, 0, text)
            self.assertIn("runs on your computer", text)
            self.assertEqual(assets.verify(Path("work/assets"), assets.load_manifest(Path("work/assets"))), [])
            write(f"{PROJECT}/brief.md", "mine")
            run("unpack", file, "--yes")
            self.assertEqual(Path(PROJECT, "brief.md").read_text(), "mine")
            run("unpack", file, "--yes", "--overwrite")
            self.assertEqual(Path(PROJECT, "brief.md").read_text(), "brief")

    def test_nothing_is_written_without_a_yes(self) -> None:
        code, _ = run("pack", PROJECT, "--json")
        self.assertEqual(code, 2)
        self.assertFalse(Path("work/packs").exists())


class UnsafePackTests(Folders):
    def test_paths_that_lead_elsewhere_are_refused(self) -> None:
        for path in (
            "../outside.txt",
            f"{PROJECT}/../../x",
            "/etc/x",
            "C:/x",
            f"{PROJECT}\\x",
            "work/analytics/events.jsonl",
            "work/projects/other/x",
            "work/assets/manifest.json",
            f"{PROJECT}/.env",
            f"{PROJECT}/CON.txt",
            "readme.md",
        ):
            with self.subTest(path=path), self.assertRaises(ValueError):
                pack.read(crafted("bad.zip", {path: b"x"}))

    def test_wrong_lists_links_and_doubles_are_refused(self) -> None:
        one, other = f"{PROJECT}/a", f"{PROJECT}/A"
        cases: dict[str, tuple[dict[str, bytes], dict[str, bytes] | None, str]] = {
            "extra": ({one: b"x"}, {}, ""),
            "double": ({one: b"x", other: b"y"}, None, ""),
            "link": ({one: b"x"}, None, one),
            "file as folder": ({one: b"x", f"{one}/b": b"y"}, None, ""),
        }
        for name, (files, listed, link) in cases.items():
            made = crafted("bad.zip", files, listed, link)
            with self.subTest(name), self.assertRaises(ValueError):
                pack.read(made)

    def test_changed_content_writes_nothing(self) -> None:
        file = crafted(
            "bad.zip", {f"{PROJECT}/a": b"xx", f"{PROJECT}/b": b"yy"}, {f"{PROJECT}/a": b"xx", f"{PROJECT}/b": b"zz"}
        )
        code, text = run("unpack", str(file), "--yes")
        self.assertEqual(code, 2, text)
        self.assertFalse(Path(PROJECT, "a").exists())
        self.assertFalse(Path("work/.unpack").exists())


if __name__ == "__main__":
    unittest.main()
