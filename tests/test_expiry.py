import contextlib
import io
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from reelskit.cli.app import main
from reelskit.project import workspace
from reelskit.project.assets import AssetRecord, save_manifest
from reelskit.project.expiry import film_notes, folder_notes, note
from reelskit.standards import LICENSE_EXPIRY_WARNING_DAYS
from support import touch

TODAY = date(2026, 6, 1)


def record(expires: object) -> AssetRecord:
    return AssetRecord("song", "music", "music/song.wav", "0" * 64, "CC0", extra={"expires": expires})


class ExpiryTests(unittest.TestCase):
    def test_warning_starts_30_days_before_the_end(self) -> None:
        self.assertEqual(LICENSE_EXPIRY_WARNING_DAYS, 30)
        for days, expected in ((31, None), (30, "expires on"), (0, "expires on"), (-1, "expired on")):
            with self.subTest(days=days):
                found = note("song.wav", record(str(TODAY + timedelta(days))), TODAY)
                if expected is None:
                    self.assertIsNone(found)
                else:
                    self.assertIn(expected, str(found))

    def test_wrong_date_is_named_and_no_date_is_silent(self) -> None:
        for value in ("soon", 2027):
            self.assertIn("must be a date", str(note("song.wav", record(value), TODAY)))
        self.assertIsNone(note("song.wav", record(""), TODAY))

    def test_film_and_folder_notes_name_the_file(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        touch(workspace.ASSETS / "music" / "song.wav")
        save_manifest(workspace.ASSETS, [record("2026-01-31")])
        film = touch(Path("reel/data/film.json"), b'{"music": "work/assets/music/song.wav"}')
        for notes in (
            film_notes(film, Path.cwd(), TODAY),
            folder_notes(Path.cwd(), [workspace.ASSETS.as_posix()], TODAY),
        ):
            self.assertEqual(len(notes), 1)
            self.assertTrue(notes[0].startswith("work/assets/music/song.wav: the license expired"))
        self.assertEqual(film_notes(touch(Path("reel/data/film.json"), b"{}"), Path.cwd(), TODAY), [])

    def test_check_names_each_note_once(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            self.assertEqual(main(["init", "reel", "--projects-root", "."]), 0)
            with patch("reelskit.cli.project.expiry.film_notes", return_value=["the license expired"]):
                self.assertEqual(main(["check", "reel"]), 0)
        self.assertEqual(output.getvalue().count("the license expired"), 1)


if __name__ == "__main__":
    unittest.main()
