import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any

from reelskit.cli.info import facts
from reelskit.delivery import metadata
from reelskit.delivery.runner import run_ffmpeg


class TagsTest(unittest.TestCase):
    def test_empty_fields_write_nothing(self) -> None:
        self.assertFalse(metadata.project_tags({"slug": "fx", "title": " ", "script": "Hello"}))

    def test_only_filled_fields_are_taken(self) -> None:
        tags = metadata.project_tags({"slug": "fx", "title": "Zima", "author": "", "language": "PL", "voice": "Anna"})
        self.assertEqual(dict(tags.values), {"title": "Zima", "project": "fx"})
        self.assertEqual(tags.language, "pol")

    def test_field_problems(self) -> None:
        self.assertEqual(metadata.field_problems({"language": "pl", "date": "2026-12-31"}), [])
        problems = metadata.field_problems({"language": "polish", "date": "31.12.2026"})
        self.assertEqual(len(problems), 2)

    def test_chapters_of_a_long_film(self) -> None:
        chapters = metadata.chapters_of([(0.5, "Start"), (30, ""), (40, "End")], 90)
        self.assertEqual(chapters, (metadata.Chapter(0.0, 40, "Start"), metadata.Chapter(40, 90, "End")))
        self.assertEqual(metadata.chapters_of([(0, "Start"), (30, "End")], 60), ())
        self.assertEqual(metadata.chapters_of([(0, "Only")], 90), ())


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg is not installed")
class FilmFileTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.film = Path(folder.name) / "fx.mp4"
        picture = ["-f", "lavfi", "-i", "color=c=black:s=64x64:d=2:r=10"]
        sound = ["-f", "lavfi", "-i", "sine=d=2"]
        run_ffmpeg(*picture, *sound, "-c:v", "libx264", "-c:a", "aac", "-shortest", self.film)

    def facts(self) -> dict[str, Any]:
        return facts(metadata.read(self.film), self.film.stat().st_size)

    def test_tags_language_and_chapters_are_read_back(self) -> None:
        chapters = (metadata.Chapter(0, 1, "Start; a=b #1"), metadata.Chapter(1, 2, "Koniec ść"))
        config = {"slug": "fx", "title": "Zima \\ lato", "author": "ZAWStudio", "description": "one\ntwo",
                  "language": "pl", "date": "2026-12-31"}  # fmt: skip
        metadata.write(self.film, metadata.project_tags(config, chapters))
        found = self.facts()
        self.assertEqual(
            found["tags"],
            {"title": "Zima \\ lato", "author": "ZAWStudio", "description": "one\ntwo", "date": "2026-12-31"},
        )
        self.assertEqual(found["language"], "pol")
        self.assertEqual(found["project"], "fx")
        self.assertEqual([chapter["title"] for chapter in found["chapters"]], ["Start; a=b #1", "Koniec ść"])

    def test_no_local_path_and_no_user_name_in_the_file(self) -> None:
        metadata.write(self.film, metadata.project_tags({"slug": "fx", "title": "Zima"}))
        content = self.film.read_bytes()
        for private in (str(self.film.parent), self.film.parent.name, str(Path.home()), Path.home().as_posix()):
            self.assertNotIn(private.encode(), content)

    def test_a_clean_file_has_no_tags(self) -> None:
        metadata.write(self.film, metadata.project_tags({"slug": "fx", "title": "Zima"}, ()))
        metadata.write(self.film, None)
        found = self.facts()
        self.assertEqual((found["tags"], found["project"], found["chapters"]), ({}, None, []))
        self.assertNotIn(b"Zima", self.film.read_bytes())
        self.assertNotIn(b"Lavf", self.film.read_bytes())

    def test_a_file_that_is_no_film_is_refused(self) -> None:
        text = self.film.with_name("notes.txt")
        text.write_text("hello", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "not a film or a sound"):
            metadata.read(text)


if __name__ == "__main__":
    unittest.main()
