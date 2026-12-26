import contextlib
import io
import json
import os
import tempfile
import unicodedata
import unittest
import zipfile
from collections.abc import Sequence
from pathlib import Path
from unittest import mock

from reelskit.cli.app import main
from reelskit.integrations.tokens import MIN_TOKEN_LENGTH
from reelskit.project import workspace
from reelskit.project.assets import scan
from reelskit.project.package import path_problems
from reelskit.project.scaffold import scaffold
from support import film_with_shared_files, touch

PROJECT = workspace.PROJECTS / "reel"
PACKAGE = PROJECT / "out" / "reel.zip"
FONT = "work/assets/fonts/Title.ttf"
SONG = "work/assets/music/song.mp3"


class PackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        scaffold(workspace.PROJECTS, "reel")

    def film(self, **fields: object) -> None:
        touch(PROJECT / "data" / "film.json", json.dumps(fields).encode())

    def describe(self, entries: dict[str, dict[str, object]]) -> None:
        """Scan the shared assets and fill in the entries of these paths."""
        records = [record.to_dict() for record in scan(workspace.ASSETS).records]
        content = [record | entries.get(record["path"], {}) for record in records]
        touch(workspace.ASSETS / "manifest.json", json.dumps({"assets": content}).encode())

    def pack(self, *options: str | Path, code: int = 0, project: Path = PROJECT) -> str:
        """Run the command without a question and return everything that it prints."""
        with contextlib.redirect_stdout(io.StringIO()) as output, contextlib.redirect_stderr(output):
            self.assertEqual(main(["pack", str(project), "--yes", *map(str, options)]), code, output.getvalue())
        return output.getvalue()

    def packed(self) -> dict[str, bytes]:
        with zipfile.ZipFile(PACKAGE) as archive:
            return {name: archive.read(name) for name in archive.namelist()}

    def assert_not_packed(self, names: Sequence[str]) -> None:
        self.assertEqual([name for name in self.packed() if name.endswith(tuple(names))], [])

    def test_the_package_has_the_project_and_only_the_shared_files_that_it_uses(self) -> None:
        film, names = film_with_shared_files(Path())
        self.film(**film)
        touch(workspace.ASSETS / "music" / "other.mp3")
        touch(workspace.PROJECTS / "other" / "data" / "reel.json")
        self.describe({})
        self.pack()
        shared = {name for name in self.packed() if name.startswith("work/assets/")}
        self.assertEqual(shared, {*names, "work/assets/manifest.json"})
        own = {file.as_posix() for file in PROJECT.rglob("*") if file.is_file()} - {PACKAGE.as_posix()}
        self.assertEqual(set(self.packed()) - shared, {"manifest.json"} | own)

    def test_a_used_file_in_a_folder_of_programs_is_packed(self) -> None:
        touch(PROJECT / "film" / "node_modules" / "tool" / "tool.js")
        touch(PROJECT / "film" / "node_modules" / "tool" / "other.js")
        touch(PROJECT / "film" / "more.html", b'<script src="node_modules/tool/tool.js"></script>')
        self.pack()
        self.assertEqual(
            [name for name in self.packed() if "node_modules" in name],
            [f"{PROJECT.as_posix()}/film/node_modules/tool/tool.js"],
        )

    def test_results_old_copies_secrets_and_events_stay(self) -> None:
        for name in ("out/reel.mp4", ".env", "film/.git/config", "data/film.json.bak2", "film/key.pem", "cookies.txt"):
            touch(PROJECT / name)
        touch(workspace.EVENTS)
        output = self.pack()
        self.assert_not_packed(["reel.mp4", ".env", "config", ".bak2", ".pem", "cookies.txt", "events.jsonl"])
        for name in ("data/film.json.bak2", "film/key.pem", "cookies.txt"):
            self.assertIn(f"[WARN] {PROJECT.as_posix()}/{name} stays here", output)

    def test_the_list_holds_every_file_with_its_license_and_sum(self) -> None:
        touch(Path(SONG))
        self.film(audio={"file": SONG})
        self.describe({"music/song.mp3": {"license": "CC0", "author": "Jan"}})
        self.pack()
        packed = self.packed()
        index = json.loads(packed.pop("manifest.json"))
        self.assertEqual({file["path"] for file in index["files"]}, set(packed))
        song = next(file for file in index["files"] if file["path"] == SONG)
        self.assertEqual((song["license"], song["bytes"]), ("CC0", 1))
        self.assertEqual(song["sha256"], "2d711642b726b04401627ca9fbac32f5c8530fb1903cc4db02258717921a4881")
        self.assertEqual(json.loads(packed["work/assets/manifest.json"])["assets"][0]["author"], "Jan")

    def test_the_packed_manifest_has_no_other_entries_and_no_prompt(self) -> None:
        for name in ("used", "secret-client"):
            touch(workspace.ASSETS / "music" / f"{name}.mp3", name.encode())
        self.film(audio={"file": "work/assets/music/used.mp3"})
        self.describe({"music/used.mp3": {"tool": "Suno", "prompt": "a song for Jan Kowalski"}})
        touch(
            PROJECT / "manifest.json",
            b'{"assets": [{"id": "a", "kind": "copy", "path": "a", "sha256": "", "prompt": "Jan"}]}',
        )
        self.pack()
        content = b"".join(content for name, content in self.packed().items() if name.endswith("manifest.json"))
        self.assertIn(b"Suno", content)
        self.assertNotIn(b"Jan", content)
        self.assertNotIn(b"secret-client", content)

    def test_files_that_perhaps_may_not_be_passed_on_are_named(self) -> None:
        for name in (FONT, SONG, "work/assets/photos/shop.jpg", "work/assets/brand/logo.png"):
            touch(Path(name), name.encode())
        touch(PROJECT / "film" / "walk.mp4")
        page = "".join(f'<img src="/{name}">' for name in ("work/assets/photos/shop.jpg", "work/assets/brand/logo.png"))
        touch(PROJECT / "film" / "more.html", f'{page}<video src="walk.mp4"></video>'.encode())
        self.film(font=FONT, audio={"file": SONG})
        self.describe({"fonts/Title.ttf": {"license": "Desktop"}, "music/song.mp3": {"license": "CC BY-NC 4.0"}})
        output = self.pack()
        self.assertIn('[WARN] read the license "Desktop", licenses for desktop fonts often forbid', output)
        self.assertIn(f"[WARN] {SONG}: CC BY-NC 4.0 does not let you pass it on for commercial use", output)
        self.assertIn("[WARN] work/assets/photos/shop.jpg has no license", output)
        self.assertIn(f"[WARN] no manifest knows these files: {PROJECT.as_posix()}/film/walk.mp4. ", output)
        self.assertNotIn("logo.png has no license", output)

    def test_a_free_license_gives_no_warning(self) -> None:
        touch(Path(FONT))
        self.film(font=FONT)
        self.describe({"fonts/Title.ttf": {"license": "SIL OFL 1.1"}})
        self.assertNotIn(FONT, "".join(line for line in self.pack().splitlines() if line.startswith("[WARN]")))

    def test_a_file_can_be_left_out(self) -> None:
        touch(Path(FONT))
        self.film(font=FONT)
        self.describe({"fonts/Title.ttf": {"license": "Desktop"}})
        self.assertNotIn(FONT, self.pack("--leave-out", Path(FONT)))
        packed = self.packed()
        self.assertNotIn(FONT, packed)
        self.assertNotIn("work/assets/manifest.json", packed)
        self.assertEqual(json.loads(packed["manifest.json"])["left_out"], [FONT])
        self.assertIn('--leave-out "Title.ttf" is not a path', self.pack("--leave-out", "Title.ttf", code=2))

    def test_a_token_in_a_text_stops_the_command_and_is_not_shown(self) -> None:
        value = "x" * MIN_TOKEN_LENGTH
        touch(PROJECT / "notes.md", b"key: " + value.encode())
        with mock.patch.dict(os.environ, REELS_WEBHOOK_TOKEN=value):
            output = self.pack(code=2)
        self.assertIn(f"cannot pack {PROJECT.as_posix()}/notes.md: it holds the token from REELS_WEBHOOK_TOKEN", output)
        self.assertNotIn(value, output)
        self.assertFalse(PACKAGE.exists())

    def test_files_outside_of_the_private_folders_are_refused(self) -> None:
        outside = touch(Path("songs/song.mp3")).resolve()
        for name in ("songs/song.mp3", outside.as_posix()):
            self.film(audio={"file": name})
            with self.subTest(name):
                self.assertIn(f"cannot pack {name}: it is outside of work/assets and work/projects", self.pack(code=2))
        self.assertIn(
            "a project must be in work/projects",
            self.pack(code=2, project=touch(Path("reel/data/film.json")).parents[1]),
        )
        self.pack("--leave-out", outside)
        self.assertNotIn(b"songs", self.packed()["manifest.json"])

    def test_names_that_another_system_cannot_save_are_refused(self) -> None:
        for name in ("aux.txt", "a:b.txt"):
            file = Path(f"{PROJECT.as_posix()}/film/{name}")
            with self.subTest(name), mock.patch("reelskit.project.pack.project_files", return_value=[file.absolute()]):
                self.assertIn(f"cannot pack {file.as_posix()}: ", self.pack(code=2))

    def test_names_that_differ_only_in_case_are_refused(self) -> None:
        names = [f"{PROJECT.as_posix()}/film/{name}" for name in ("photo.jpg", "photo.JPG")]
        problem = f"{names[1]}: Windows and macOS cannot keep it next to {names[0]}"
        self.assertEqual(path_problems(PROJECT.as_posix(), names), [problem])

    def test_polish_names_have_one_form(self) -> None:
        name = unicodedata.normalize("NFD", "żółw.mp3")
        touch(workspace.ASSETS / "music" / name)
        self.film(audio={"file": f"work/assets/music/{name}"})
        self.describe({f"music/{name}": {"license": "CC0"}})
        self.pack()
        self.assertIn("work/assets/music/żółw.mp3", self.packed())
        self.assertEqual(json.loads(self.packed()["work/assets/manifest.json"])["assets"][0]["path"], "music/żółw.mp3")

    def test_the_list_is_shown_before_the_question(self) -> None:
        for answer in ("", "n"):
            with (
                self.subTest(answer),
                contextlib.redirect_stdout(io.StringIO()) as output,
                mock.patch("builtins.input", side_effect=lambda question, answer=answer: print(question) or answer),
            ):
                self.assertEqual(main(["pack", str(PROJECT)]), 0)
            text = output.getvalue()
            self.assertRegex(text, r"(?s)data/reel\.json.*Pack \d files\?")
            self.assertIn("Nothing was written.", text)
            self.assertFalse(PACKAGE.exists())

    def test_the_package_cannot_become_a_part_of_the_next_one(self) -> None:
        self.assertIn("would become a part of the next package", self.pack("--out", PROJECT / "reel.zip", code=2))
        self.pack("--out", "sent.zip")
        self.assertTrue(Path("sent.zip").is_file())

    def test_a_film_with_problems_is_packed_with_a_warning(self) -> None:
        self.assertNotIn("`reels check` finds", self.pack())
        self.film(duration_s=4, scenes=[])
        self.assertIn("[WARN] `reels check` finds", self.pack())
