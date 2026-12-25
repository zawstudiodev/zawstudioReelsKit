import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelskit.project import sources
from reelskit.project.assets import sha256_file
from reelskit.project.sources import Sources, differences, snapshot
from support import ROOT, touch


def paths(files: tuple[sources.SourceFile, ...]) -> list[str]:
    return [file.path for file in files]


class SourcesTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.project = self.root / "work" / "projects" / "żółw"
        self.write("data/film.json", "{}")

    def write(self, name: str, content: str) -> Path:
        return touch(self.project / name, content.encode())

    def asset(self, name: str) -> Path:
        return touch(self.root / name, name.encode())

    def snapshot(self) -> Sources:
        return snapshot(self.project, self.root)


class SnapshotTests(SourcesTestCase):
    def test_project_files_are_recorded_without_films_and_hidden_files(self) -> None:
        self.write("film/scena 1.html", "")
        self.write("film/out/part.js", "")
        for name in (
            "out/film.mp4",
            "out/film-v01.json",
            ".env",
            ".cache/a.txt",
            "film/__pycache__/a.pyc",
            "Thumbs.db",
        ):
            self.write(name, "")
        found = self.snapshot()
        self.assertEqual(paths(found.project_files), ["data/film.json", "film/out/part.js", "film/scena 1.html"])
        self.assertEqual(found.project_files[0].sha256, sha256_file(self.project / "data/film.json"))
        self.assertEqual(found.assets, ())

    def test_shared_files_named_in_json_are_assets(self) -> None:
        names = ["work/assets/fonts/Główny.ttf", "work/assets/music/it's.wav"]
        for name in (*names, "work/assets/photos/unused.png"):
            self.asset(name)
        content = {"font": names[0], "audio": {"file": names[1]}, "logo": "work/assets/none.png", "text": "work"}
        for ascii_only in (True, False):
            with self.subTest(ascii_only=ascii_only):
                self.write("data/film.json", json.dumps(content, ensure_ascii=ascii_only))
                self.assertEqual(paths(self.snapshot().assets), names)

    def test_links_of_a_page_are_followed_into_its_stylesheets(self) -> None:
        for name in ("fonts/A.woff2", "photos/two words.png", "photos/b.png", "photos/c.svg", "photos/d.jpg"):
            self.asset(f"work/assets/{name}")
        touch(self.root / "work/assets/brand.css", b"@font-face { src: url(fonts/A.woff2?v=2#x) }")
        self.write(
            "film/index.html",
            """<p>Don't stop</p><link href=/work/assets/brand.css><img src='/work/assets/photos/two%20words.png'>
            <script>show("../../../assets/photos/b.png", `/work/assets/photos/c.svg`)</script>
            <i style="background: url('/work/assets/photos/d.jpg')"></i><img src="https://example.com/e.png">""",
        )
        expected = [
            "brand.css",
            "fonts/A.woff2",
            "photos/b.png",
            "photos/c.svg",
            "photos/d.jpg",
            "photos/two words.png",
        ]
        self.assertEqual(paths(self.snapshot().assets), [f"work/assets/{name}" for name in expected])

    def test_files_outside_the_run_folder_are_never_recorded(self) -> None:
        outside = touch(self.root / "private.txt")
        inner = self.root / "work"
        self.write("data/film.json", json.dumps({"a": str(outside), "b": "../private.txt"}))
        self.assertEqual(snapshot(self.project, inner).assets, ())
        elsewhere = Path(self.enterContext(tempfile.TemporaryDirectory()))
        found = snapshot(self.project, elsewhere)
        self.assertEqual((paths(found.project_files), found.assets), (["data/film.json"], ()))

    def test_damaged_json_and_binary_text_are_only_hashed(self) -> None:
        self.write("data/film.json", "{")
        touch(self.project / "film/film.js", b"\xff\xfe\x00'")
        self.assertEqual(paths(self.snapshot().project_files), ["data/film.json", "film/film.js"])


class DifferenceTests(SourcesTestCase):
    def test_every_kind_of_change_is_named(self) -> None:
        font, logo = self.asset("work/assets/A.ttf"), self.asset("work/assets/logo.png")
        self.write("data/film.json", json.dumps([font.relative_to(self.root).as_posix()]))
        self.write("brief.md", "old")
        before = self.snapshot()
        self.assertEqual(differences(before, self.snapshot()), [])
        touch(font, b"other font")
        (self.project / "brief.md").unlink()
        self.write("data/film.json", json.dumps([str(file.relative_to(self.root)) for file in (font, logo)]))
        self.write("film/film.js", "")
        expected = ["changed data/film.json", "added film/film.js", "removed brief.md"]
        expected += ["changed work/assets/A.ttf", "added work/assets/logo.png"]
        self.assertEqual(differences(before, self.snapshot()), expected)


class GitTests(SourcesTestCase):
    def setUp(self) -> None:
        """Hide the git variables of the caller. They can point to another repository, for example in a git hook."""
        super().setUp()
        own = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
        self.enterContext(mock.patch.dict(os.environ, own, clear=True))

    def git(self, *arguments: str) -> str:
        identity = ("-c", "user.name=Test", "-c", "user.email=", "-c", "commit.gpgsign=false")
        command = ["git", *identity, *arguments]
        return subprocess.run(command, cwd=self.root, check=True, capture_output=True, text=True).stdout.strip()

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_commit_is_known_only_for_a_project_that_git_tracks(self) -> None:
        self.git("init", "-q")
        self.assertIsNone(self.snapshot().commit)
        self.git("add", ".")
        self.assertIsNone(self.snapshot().commit, "there is no commit yet")
        self.git("commit", "-q", "-m", "First")
        found = self.snapshot()
        self.assertEqual((found.commit, found.uncommitted_changes), (self.git("rev-parse", "HEAD"), False))
        self.write("data/film.json", "[]")
        self.assertTrue(self.snapshot().uncommitted_changes)
        ignored = touch(self.root / "other/data/film.json").parents[1]
        self.assertEqual(snapshot(ignored, self.root).commit, None)

    def test_missing_or_broken_git_changes_nothing_else(self) -> None:
        for found, program in (("no program", None), ("not git", str(touch(self.root / "git.txt")))):
            with self.subTest(found), mock.patch.object(shutil, "which", return_value=program):
                result = self.snapshot()
                self.assertEqual((result.commit, result.uncommitted_changes), (None, False))
                self.assertEqual(paths(result.project_files), ["data/film.json"])

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_versions_are_ignored_by_git(self) -> None:
        self.git("init", "-q")
        shutil.copyfile(ROOT / ".gitignore", self.root / ".gitignore")
        folders = ("work/projects/reel", "examples/text-film", "elsewhere/reel")
        names = [f"{folder}/out/reel-v01.{kind}" for folder in folders for kind in ("mp4", "json")]
        self.assertEqual(self.git("check-ignore", *names).splitlines(), names)


if __name__ == "__main__":
    unittest.main()
