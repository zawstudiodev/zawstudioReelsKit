import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelskit.project import finished_films
from reelskit.project.assets import sha256_file
from reelskit.project.finished_films import RECORD, Finished
from support import touch


class FinishedFilmsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_saved_films_are_read_again(self) -> None:
        films = {"żółw.mp4": Finished("a", "b", 3.5, True), "b.mp4": Finished("c", "d", None, False)}
        finished_films.save(self.folder, films)
        self.assertEqual(finished_films.load(self.folder), films)

    def test_missing_or_damaged_record_counts_as_no_films(self) -> None:
        self.assertEqual(finished_films.load(self.folder), {})
        for content in (b"{", b"[]", b'{"a.mp4": 1}', b'{"a.mp4": {"made_from": "a"}}', b"\xff"):
            with self.subTest(content):
                touch(self.folder / RECORD, content)
                self.assertEqual(finished_films.load(self.folder), {})

    def test_only_the_same_film_from_the_same_sources_is_current(self) -> None:
        film = touch(self.folder / "a.mp4")
        record = Finished("sources", sha256_file(film), 3, True)
        self.assertTrue(finished_films.is_current(film, record, "sources"))
        self.assertFalse(finished_films.is_current(film, record, "other"))
        self.assertFalse(finished_films.is_current(film, None, "sources"))
        touch(film, b"y")
        self.assertFalse(finished_films.is_current(film, record, "sources"))
        film.unlink()
        self.assertFalse(finished_films.is_current(film, record, "sources"))


class SumTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_moved_folder_keeps_the_sums(self) -> None:
        first, second = (touch(self.root / name / "film" / "a.js") for name in ("first", "second"))
        sums = finished_films.sums([first], self.root / "first")
        self.assertEqual(list(sums), ["film/a.js"])
        self.assertEqual(finished_films.sums([second], self.root / "second"), sums)

    def test_changed_file_has_another_sum(self) -> None:
        file = touch(self.root / "a.js")
        before = finished_films.sums([file], self.root)
        self.assertEqual(finished_films.sums([file], self.root), before)
        touch(file, b"longer")
        self.assertNotEqual(finished_films.sums([file], self.root), before)

    def test_large_file_is_read_once(self) -> None:
        file = touch(self.root / "clip.mp4")
        with mock.patch.object(finished_films, "sha256_file", return_value="sum") as read:
            for _ in range(3):
                finished_films.sums([file, file], self.root)
        read.assert_called_once()

    def test_file_that_cannot_be_read_never_counts_as_the_same(self) -> None:
        file = self.root / "none.js"
        self.assertNotEqual(finished_films.sums([file], self.root), finished_films.sums([file], self.root))

    def test_facts_decide_together_and_in_any_order_of_their_names(self) -> None:
        self.assertEqual(finished_films.made_from({"a": 1, "b": 2}), finished_films.made_from({"b": 2, "a": 1}))
        self.assertNotEqual(finished_films.made_from({"a": 1}), finished_films.made_from({"a": "1"}))


if __name__ == "__main__":
    unittest.main()
