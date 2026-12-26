from __future__ import annotations

import os
import tempfile
import threading
import unittest
from collections.abc import Iterable
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.motion.access import film_access
from reelskit.motion.spec import MotionSpec
from reelskit.preview import film_page
from reelskit.preview.board import Board
from reelskit.preview.clip_store import UNREADABLE, ClipStore
from reelskit.preview.films import Media, PageFilm, TextFilm
from reelskit.preview.studio import Studio
from reelskit.preview.watcher import Watcher
from support import film_spec, touch

WAIT_S = 10.0
PAGE = "work/projects/demo/film/index.html"
CLIP = {"name": "0", "path": "/work/projects/demo/assets/a.mp4", "from": 0, "speed": 1, "pictures": [0, 1]}


def page_film(root: Path, **changes: Any) -> PageFilm:
    spec = MotionSpec(PAGE, 2, **changes)
    return PageFilm(root / "work/projects/demo", root, spec, film_access(root, PAGE, spec.allow_folders), ("BRAND",))


class FolderTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()


class BoardTests(unittest.TestCase):
    def test_reader_waits_only_when_it_knows_the_newest_facts(self) -> None:
        board = Board()
        board.tell(version=1)
        self.assertEqual(board.read(0, WAIT_S), {"version": 1, "number": 1})
        self.assertEqual(board.read(1, 0.01), {"version": 1, "number": 1})
        self.assertEqual(board.read(7, WAIT_S)["number"], 1)

    def test_news_wake_a_waiting_reader(self) -> None:
        board = Board()
        teller = threading.Timer(0.05, board.tell, kwargs={"version": 2})
        teller.start()
        self.addCleanup(teller.join)
        self.assertEqual(board.read(0, WAIT_S)["version"], 2)

    def test_equal_facts_are_no_news(self) -> None:
        board = Board()
        for problems in ([], [], ["a"], ["a"]):
            board.tell(problems=problems)
        self.assertEqual(board.read(), {"problems": ["a"], "number": 2})


class WatcherTests(FolderTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.project = self.root / "work/projects/demo"
        self.film = touch(self.project / "data/film.json", b"{}")
        self.watcher = Watcher(self.project, self.root)

    def test_new_changed_and_removed_files_are_found_once(self) -> None:
        self.assertEqual(self.watcher.changes(), set())
        added = touch(self.project / "assets/żółty plik.png")
        self.film.write_bytes(b"{ }")
        self.assertEqual(self.watcher.changes(), {added, self.film})
        self.assertEqual(self.watcher.changes(), set())
        added.unlink()
        self.assertEqual(self.watcher.changes(), {added})

    def test_change_with_the_same_size_is_found_by_its_date(self) -> None:
        date = self.film.stat().st_mtime_ns + 10**9
        os.utime(self.film, ns=(date, date))
        self.assertEqual(self.watcher.changes(), {self.film})

    def test_used_shared_files_and_the_finished_film_count_but_other_results_do_not(self) -> None:
        self.film.write_text('{"font": "work/assets/fonts/a.ttf"}', encoding="utf-8")
        self.watcher.changes()
        shared = touch(self.root / "work/assets/fonts/a.ttf")
        touch(self.root / "work/assets/fonts/b.ttf")
        film = touch(self.project / "out/demo.mp4")
        touch(self.project / "out/cover.png")
        touch(self.project / ".cache/clips/0.jpg")
        touch(self.root / "work/projects/other/data/film.json")
        self.assertEqual(self.watcher.changes(), {shared, film})


class StudioTests(FolderTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.published: list[tuple[int, Media]] = []
        self.news = threading.Semaphore(0)
        self.studio = Studio(self.root, self.publish)
        self.addCleanup(self.studio.close)

    def publish(self, number: int, media: Media) -> None:
        self.published.append((number, media))
        self.news.release()

    def film(self, results: Iterable[Media | Exception]) -> mock.Mock:
        return mock.Mock(make_media=mock.Mock(side_effect=list(results)))

    def test_new_media_replace_the_old_file(self) -> None:
        files = [touch(self.root / name) for name in ("media-1.wav", "media-2.wav")]
        for number, file in enumerate(files, start=1):
            self.studio.order(number, self.film([Media(file)]))
            self.assertTrue(self.news.acquire(timeout=WAIT_S))
            self.assertEqual(self.studio.file(number), file)
        self.assertIsNone(self.studio.file(1))
        self.studio.close()
        self.assertEqual([file.exists() for file in files], [False, True])

    def test_finished_film_of_the_user_is_never_removed(self) -> None:
        film = touch(self.root / "out/demo.mp4")
        for number, media in enumerate((Media(film), Media()), start=1):
            self.studio.order(number, self.film([media]))
            self.assertTrue(self.news.acquire(timeout=WAIT_S))
        self.studio.close()
        self.assertTrue(film.is_file())

    def test_failure_becomes_a_note_and_the_next_film_is_made(self) -> None:
        self.studio.order(1, self.film([ValueError("compose() returns no usable sound")]))
        self.assertTrue(self.news.acquire(timeout=WAIT_S))
        self.studio.order(2, self.film([Media()]))
        self.assertTrue(self.news.acquire(timeout=WAIT_S))
        self.assertEqual(self.published, [(1, Media(note="compose() returns no usable sound")), (2, Media())])

    def test_media_of_a_film_that_changed_meanwhile_are_not_shown(self) -> None:
        started, changed = threading.Event(), threading.Event()

        def make(target: Path) -> Media:
            started.set()
            changed.wait(WAIT_S)
            return Media(note="old")

        self.studio.order(1, mock.Mock(make_media=make))
        self.assertTrue(started.wait(WAIT_S))
        self.studio.order(2, self.film([Media(note="new")]))
        changed.set()
        self.assertTrue(self.news.acquire(timeout=WAIT_S))
        self.assertEqual(self.published, [(2, Media(note="new"))])


class FilmPageTests(FolderTestCase):
    def test_script_comes_before_every_script_of_the_page(self) -> None:
        film = page_film(self.root)
        tag = '<script src="/@preview/film.js" data-fps="30" data-frames="60"></script>'
        pages = {
            "<!DOCTYPE html><html lang='pl'><head id=a><script src=a.js>": "<!DOCTYPE html><html lang='pl'><head id=a>",
            "<!doctype html>\n<html><script>1</script>": "<!doctype html>\n<html>",
            "<!doctype html><script>1</script><p>ż": "<!doctype html>",
            "<script>1</script>": "",
            "<header></header><script>1</script>": "",
        }
        for page, start in pages.items():
            with self.subTest(page):
                result = film_page.with_script(page.encode(), film).decode()
                self.assertEqual(result, start + tag + page.removeprefix(start))

    def test_brand_of_the_workspace_is_ready_before_the_film(self) -> None:
        self.assertTrue(film_page.script(page_film(self.root)).startswith(b"BRAND\n(() => {"))

    def test_page_gets_only_the_addresses_that_the_user_allowed(self) -> None:
        viewers = ["http://127.0.0.1:1", "http://localhost:1"]
        closed = film_page.policy(page_film(self.root), viewers)
        self.assertNotIn("http", closed.split("frame-ancestors")[0])
        self.assertTrue(closed.endswith("frame-ancestors http://127.0.0.1:1 http://localhost:1"))
        opened = film_page.policy(page_film(self.root, allow_network=("https://fonts.example",)), viewers)
        self.assertIn(" https://fonts.example wss://fonts.example;", opened)


class FilmTests(FolderTestCase):
    def test_picture_of_an_animated_film_does_not_change_its_sound(self) -> None:
        film = page_film(self.root)
        self.assertFalse(film.plays({Path("logo.PNG"), Path("photo.jpg")}))
        self.assertTrue(film.plays({Path("logo.png"), Path("score.py")}))

    def test_sound_comes_from_the_finished_film_when_the_packages_are_missing(self) -> None:
        film = page_film(self.root)
        with mock.patch("reelskit.preview.films.compose_score", side_effect=ModuleNotFoundError(name="numpy")):
            note = film.make_media(self.root / "media-1").note
            self.assertRegex(note, r"^no sound, because the package numpy is missing\. Run: .*pip install ")
            finished = touch(self.root / "work/projects/demo/out/demo.mp4")
            with mock.patch("reelskit.preview.films.has_sound", return_value=True):
                self.assertEqual(
                    film.make_media(self.root / "media-1"), Media(finished, "the sound comes from demo.mp4")
                )
                page = touch(self.root / PAGE)
                later = finished.stat().st_mtime + 5
                os.utime(page, (later, later))
                self.assertIn("older than the project", film.make_media(self.root / "media-1").note)

    def test_text_film_has_at_least_one_frame(self) -> None:
        lengths = {0.01: 1, 0.5: 15, 15: 450}
        films = [TextFilm(self.root, film_spec(duration_s=length, scenes=[])) for length in lengths]
        self.assertEqual([film.frames for film in films], list(lengths.values()))


class ClipStoreTests(FolderTestCase):
    def test_list_that_is_not_a_list_of_clips_is_refused(self) -> None:
        store = ClipStore(self.root, lambda: None)
        self.addCleanup(store.close)
        spec = page_film(self.root).spec
        wrong: list[Any] = [
            [1],
            [{}],
            [CLIP | {"from": None}],
            [CLIP | {"speed": 0}],
            [CLIP | {"speed": "nan"}],
            [CLIP | {"from": "inf"}],
            [CLIP | {"pictures": 3}],
        ]
        for listed in wrong:
            with self.subTest(listed), self.assertRaisesRegex(ValueError, UNREADABLE):
                store.address(spec, listed)

    def test_file_outside_the_film_is_refused(self) -> None:
        touch(self.root / PAGE)
        touch(self.root / "private/a.mp4")
        store = ClipStore(self.root, lambda: None)
        self.addCleanup(store.close)
        with self.assertRaises((OSError, RuntimeError, ValueError)):
            store.address(page_film(self.root).spec, [CLIP | {"path": "/private/a.mp4"}])


if __name__ == "__main__":
    unittest.main()
