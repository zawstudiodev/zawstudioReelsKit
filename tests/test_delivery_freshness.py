import json
import os
import tempfile
import time
import unittest
from pathlib import Path

from reelskit.delivery.freshness import changed_input
from support import touch

RENDERED = 1_000_000


class ChangedInputTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.project = self.root / "projects/reel"
        self.engine = self.file(
            "projects/reel/data/film.json", -9, json.dumps({"scenes": [{"image": "shared/logo.png"}]})
        )
        self.film = self.file("projects/reel/out/reel.mp4", 0)

    def file(self, name: str, seconds: int, content: str = "x") -> Path:
        """Create a file that is this much newer than the film."""
        path = touch(self.root / name, content.encode())
        os.utime(path, (RENDERED + seconds, RENDERED + seconds))
        return path

    def changed(self) -> Path | None:
        return changed_input(self.project, self.engine, self.film, self.root)

    def test_film_newer_than_its_files_is_up_to_date(self) -> None:
        self.file("projects/reel/film/index.html", -1)
        self.file("shared/logo.png", 0)
        self.assertIsNone(self.changed())

    def test_newest_changed_file_of_the_project_is_named(self) -> None:
        self.file("projects/reel/data/captions.json", 5)
        page = self.file("projects/reel/film/parts/zażółć.js", 9)
        self.assertEqual(self.changed(), page)

    def test_file_elsewhere_counts_when_the_film_names_it(self) -> None:
        self.file("shared/other.png", 9)
        self.assertIsNone(self.changed())
        logo = self.file("shared/logo.png", 1)
        self.assertEqual(self.changed(), logo)

    def test_results_notes_and_hidden_files_do_not_count(self) -> None:
        names = ("out/cover.png", "brief.md", ".cache/page.js", "film/.DS_Store", "film/.cache/page.js")
        for name in (*names, "film/__pycache__/score.pyc", "assets/Thumbs.db", "assets/~$text.docx", "~$brief.docx"):
            with self.subTest(name=name):
                self.file(f"projects/reel/{name}", 9)
                self.assertIsNone(self.changed())

    def test_file_next_to_the_folders_counts_when_it_is_code_or_the_code_names_it(self) -> None:
        self.file("projects/reel/film/index.html", -5, '<img src="../logo%20one.png"> <img src="../żółw.png">')
        for name in ("publish.md", "preview.gif", "cover.png"):
            self.file(f"projects/reel/{name}", 9)
        self.assertIsNone(self.changed())
        for name in ("logo one.png", "żółw.png", "start.js", "sounds.py"):
            with self.subTest(name=name):
                path = self.file(f"projects/reel/{name}", 9)
                self.assertEqual(self.changed(), path)
                path.unlink()

    def test_older_file_counts_when_it_came_after_the_render(self) -> None:
        self.file("projects/reel/assets/logo.png", -9)
        for name, seconds, up_to_date in (
            ("the film is newer than all files", 30, True),
            ("the files came after the film", -30, False),
            ("the film was copied with them", -120, True),
        ):
            with self.subTest(name):
                rendered = time.time() + seconds
                os.utime(self.film, (rendered, rendered))
                self.assertEqual(self.changed() is None, up_to_date)


if __name__ == "__main__":
    unittest.main()
