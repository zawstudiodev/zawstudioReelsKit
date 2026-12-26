from __future__ import annotations

import contextlib
import http.client
import json
import tempfile
import threading
import time
import unittest
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import Any
from unittest import mock
from urllib.parse import urlsplit

from reelskit.motion.access import Refused
from reelskit.preview import server
from reelskit.preview.films import Media, TextFilm
from reelskit.preview.server import NEWS_LIMIT_S, OWN_HEADER, open_preview
from reelskit.preview.session import Session
from support import FONT, touch

WAIT_S = 10.0
PROJECT = "work/projects/demo"
PAGE = f"{PROJECT}/film/index.html"
MOTION = {"page": PAGE, "duration": 3}
TEXT = {
    "duration_s": 3,
    "size": [1080, 1920],
    "background": "#0B0B0F",
    "font": FONT,
    "scenes": [{"start": 0, "end": 3, "text": "ZAWStudio"}],
}
OWN = {OWN_HEADER: "1"}

type Reply = tuple[int, Mapping[str, str], bytes]


class PreviewTestCase(unittest.TestCase):
    """Opens the preview of a project. The film is never drawn and its sound never made, so no program is needed."""

    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.project = self.root / PROJECT
        self.page = touch(self.root / PAGE, "<!doctype html><head><title>Żółty</title>".encode())
        self.saved: list[float] = []

    def write(self, name: str, content: object) -> Path:
        return touch(self.project / name, json.dumps(content).encode())

    def save_frame(self, second: float) -> Path:
        self.saved.append(second)
        return Path("out/frame.png")

    def open_session(self) -> Session:
        folder = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        return self.enterContext(contextlib.closing(Session(self.project, self.root, folder, self.save_frame)))

    def wait_for(self, session: Session, fits: Callable[[dict[str, Any]], bool]) -> dict[str, Any]:
        """Return the first facts that fit. The page learns about them in the same way."""
        seen, end = 0, time.monotonic() + WAIT_S
        while time.monotonic() < end:
            facts: dict[str, Any] = session.board.read(seen, end - time.monotonic())
            if fits(facts):
                return facts
            seen = facts["number"]
        self.fail(f"the facts never came, the last ones are {facts}")


class SessionTests(PreviewTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.write("data/motion.json", MOTION)

    def test_first_facts_describe_the_film(self) -> None:
        facts = self.open_session().board.read()
        shown = {name: facts[name] for name in ("name", "version", "kind", "page", "frames", "fps", "width", "height")}
        expected = {"name": "demo", "version": 1, "kind": "page", "page": PAGE, "frames": 90, "fps": 30}
        self.assertEqual(shown, expected | {"width": 1080, "height": 1920})
        self.assertEqual((facts["problems"], facts["platform"]), ([], "all"))

    def test_saved_change_is_known_within_a_second(self) -> None:
        session, times = self.open_session(), []
        for version in (2, 3, 4):
            started = time.monotonic()
            self.page.write_text(f"<!doctype html><p>{version}</p>", encoding="utf-8")
            self.wait_for(session, lambda facts, wanted=version: facts["version"] == wanted)  # type: ignore[misc]
            times.append(time.monotonic() - started)
        self.assertLess(min(times), 1)

    def test_broken_file_keeps_the_last_film_until_it_is_repaired(self) -> None:
        session = self.open_session()
        path = touch(self.project / "data/motion.json", b'{"page": ')
        facts = self.wait_for(session, lambda facts: bool(facts["problems"]))
        self.assertEqual((facts["version"], facts["frames"]), (1, 90))
        self.assertIn("motion.json: invalid JSON", facts["problems"][0])
        path.write_text(json.dumps(MOTION | {"duration": 4}), encoding="utf-8")
        facts = self.wait_for(session, lambda facts: facts["version"] == 2)
        self.assertEqual((facts["problems"], facts["frames"]), ([], 120))

    def test_new_frame_rate_and_platform_reach_the_page(self) -> None:
        session = self.open_session()
        self.write("data/reel.json", {"platform": "tiktok", "fps": 60})
        facts = self.wait_for(session, lambda facts: facts["version"] == 2)
        self.assertEqual((facts["platform"], facts["fps"], facts["frames"]), ("tiktok", 60, 180))

    def test_new_finished_film_does_not_reload_the_page(self) -> None:
        session = self.open_session()
        touch(self.project / "out/demo.mp4")
        time.sleep(0.6)
        self.assertEqual(session.board.read()["version"], 1)
        self.page.write_text("<!doctype html><p>New</p>", encoding="utf-8")
        self.assertEqual(self.wait_for(session, lambda facts: facts["version"] > 1)["version"], 2)

    def test_files_that_the_page_cannot_use_are_named(self) -> None:
        touch(self.project / "film/captions.json", b"[1,]")
        touch(self.project / "film/data.json", b"\xef\xbb\xbf[1]")
        touch(self.root / ".env", b"SECRET=1")
        session = self.open_session()
        self.assertEqual(session.find(f"/{PAGE}?a=1"), self.page)
        session.find(f"/{PROJECT}/film/data.json")
        session.find(f"/{PROJECT}/film/captions.json")
        for address in ("/favicon.ico", f"/{PROJECT}/film/%C5%BC.png", f"/{PROJECT}/film/%C5%BC.png", "/.env"):
            with self.subTest(address), self.assertRaises((FileNotFoundError, Refused)):
                session.find(address)
        facts: dict[str, Any] = session.board.read()
        broken, lost, secret = facts["file_problems"]
        self.assertRegex(broken, r"film/captions\.json: invalid JSON: .+ line 1 column ")
        self.assertEqual(lost, f"cannot load {PROJECT}/film/ż.png (status 404)")
        self.assertRegex(secret, r"^cannot load \.env \(status 403\): ")

    def test_closed_session_leaves_no_thread(self) -> None:
        before = threading.active_count()
        with contextlib.closing(Session(self.project, self.root, self.root, self.save_frame)):
            self.assertGreater(threading.active_count(), before)
        self.assertEqual(threading.active_count(), before)

    def test_project_without_a_film_is_refused(self) -> None:
        (self.project / "data/motion.json").unlink()
        with self.assertRaisesRegex(FileNotFoundError, "no motion.json or film.json"):
            self.open_session()


class TextFilmTests(PreviewTestCase):
    def setUp(self) -> None:
        super().setUp()
        touch(self.root / FONT)
        self.write("data/film.json", TEXT)
        self.drawn: list[int] = []
        self.enterContext(mock.patch("reelskit.preview.films.validate_film", return_value=[]))
        self.enterContext(mock.patch.object(TextFilm, "save_frame", self.draw))
        self.enterContext(mock.patch.object(TextFilm, "make_media", self.make_draft))

    def draw(self, number: int, target: Path) -> None:
        self.drawn.append(number)
        target.write_bytes(b"picture")

    def make_draft(self, target: Path) -> Media:
        return Media(touch(target.with_suffix(".mp4"), b"draft"))

    def test_draft_of_the_newest_version_can_be_played(self) -> None:
        session = self.open_session()
        self.wait_for(session, lambda facts: facts["media"] == 1 and not facts["making"])
        self.assertEqual(session.media(1), b"draft")
        self.write("data/film.json", TEXT | {"duration_s": 4})
        self.wait_for(session, lambda facts: facts["version"] == facts["media"] == 2)
        with self.assertRaisesRegex(FileNotFoundError, "no sound or draft 1"):
            session.media(1)

    def test_frame_outside_the_film_becomes_the_nearest_one(self) -> None:
        session = self.open_session()
        self.assertEqual([session.frame(number) for number in (-1, 7, 90)], [b"picture"] * 3)
        self.assertEqual(self.drawn, [0, 7, 89])
        session.save_frame(1000)
        self.assertEqual(self.saved, [89 / 30])


class ServerTests(PreviewTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.write("data/motion.json", MOTION)
        self.session = self.open_session()
        self.kit = self.enterContext(self.serving(0))
        self.film = json.loads(self.ask(self.kit, "/state?seen=0")[2])["film"]

    @contextlib.contextmanager
    def serving(self, port: int | None) -> Iterator[str]:
        with open_preview(self.session, port) as (address, serve):
            serving = threading.Thread(target=serve, daemon=True)
            serving.start()
            yield address
            serve.__self__.shutdown()  # type: ignore[attr-defined]
            serving.join(WAIT_S)

    def ask(self, server: str, path: str, body: object = None, headers: Mapping[str, str] = OWN) -> Reply:
        with contextlib.closing(http.client.HTTPConnection(urlsplit(server).netloc, timeout=WAIT_S)) as connection:
            sent = None if body is None else json.dumps(body)
            connection.request("GET" if sent is None else "POST", path, sent, dict(headers))
            answer = connection.getresponse()
            return answer.status, dict(answer.getheaders()), answer.read()

    def test_every_file_of_the_page_is_sent_and_nothing_else(self) -> None:
        page = Path(server.__file__).parent / "page"
        own = {f"/{file.name}" for file in page.iterdir()} - {"/index.html", "/film.js"} | {"/"}
        self.assertEqual(set(server.PAGE_FILES), own)
        for path in own:
            self.assertEqual(self.ask(self.kit, path)[0], 200)
        for path in ("/index.html", "/film.js", "/../server.py", "/%2e%2e/server.py", f"/{PAGE}"):
            self.assertEqual(self.ask(self.kit, path)[0], 404)

    def test_servers_listen_only_on_this_computer(self) -> None:
        self.assertEqual({urlsplit(address).hostname for address in (self.kit, self.film)}, {"127.0.0.1"})

    def test_site_with_a_name_that_leads_here_gets_nothing(self) -> None:
        for address in (self.kit, self.film):
            port = urlsplit(address).port
            for host, status in ((f"localhost:{port}", 200), ("evil.example", 403), (f"evil.example:{port}", 403)):
                with self.subTest(address=address, host=host):
                    path = "/" if address == self.kit else f"/{PAGE}"
                    self.assertEqual(self.ask(address, path, headers={"Host": host})[0], status)

    def test_another_site_cannot_save_or_cut_anything(self) -> None:
        for path in ("/save", "/clips"):
            self.assertEqual(self.ask(self.kit, path, 3, {"Origin": self.film})[0], 403)
        self.assertEqual(self.saved, [])
        self.assertNotIn("Access-Control-Allow-Origin", self.ask(self.kit, "/state?seen=0")[1])

    def test_page_and_film_name_each_other_in_their_rules(self) -> None:
        page = self.ask(self.kit, "/")[1]["Content-Security-Policy"]
        self.assertIn(f"frame-src {self.film};", page)
        film = self.ask(self.film, f"/{PAGE}")[1]["Content-Security-Policy"]
        self.assertIn(f"frame-ancestors {self.kit} ", film)

    def test_film_page_gets_the_script_and_other_files_stay_as_they_are(self) -> None:
        status, headers, body = self.ask(self.film, f"/{PAGE}?v=1")
        self.assertEqual((status, headers["Content-Type"]), (200, "text/html"))
        self.assertIn(b'<head><script src="/@preview/film.js" data-fps="30" data-frames="90">', body)
        self.assertEqual(int(headers["Content-Length"]), len(body))
        other = touch(self.project / "film/other.html", b"<head>")
        self.assertEqual(self.ask(self.film, f"/{PROJECT}/film/{other.name}")[2], b"<head>")
        script = self.ask(self.film, "/@preview/film.js")
        self.assertEqual((script[0], script[1]["Content-Type"]), (200, "text/javascript"))
        self.assertEqual(self.ask(self.film, "/@reelskit/motion.js")[0], 200)
        self.assertEqual(self.ask(self.film, "/.env")[0], 403)

    def test_saved_frame_is_named(self) -> None:
        status, _, body = self.ask(self.kit, "/save", 45)
        self.assertEqual((status, json.loads(body), self.saved), (200, {"file": "out/frame.png"}, [1.5]))

    def test_wrong_question_gets_a_reason(self) -> None:
        questions: tuple[tuple[str, object], ...] = (
            ("/state", None),
            ("/media?version=9", None),
            ("/frame?number=1", None),
            ("/clips", 5),
            ("/save", []),
        )
        for path, body in questions:
            with self.subTest(path):
                status, headers, answer = self.ask(self.kit, path, body)
                self.assertEqual((status, headers["Content-Type"]), (409, "application/json"))
                self.assertTrue(json.loads(answer)["problem"])

    def test_page_waits_for_news_and_gets_them_at_once(self) -> None:
        facts = json.loads(self.ask(self.kit, "/state?seen=0")[2])
        started = time.monotonic()
        while facts["version"] == 1:
            self.page.write_text(f"<!doctype html><p>{facts['number']}</p>", encoding="utf-8")
            facts = json.loads(self.ask(self.kit, f"/state?seen={facts['number']}")[2])
        self.assertLess(time.monotonic() - started, NEWS_LIMIT_S / 2)

    def test_chosen_port_that_is_taken_is_an_error_and_the_usual_one_is_replaced(self) -> None:
        taken = urlsplit(self.kit).port
        assert taken is not None
        with self.assertRaisesRegex(ValueError, f"port {taken} is not free"), self.serving(taken):
            self.fail("two previews share one port")
        with mock.patch.object(server, "DEFAULT_PORT", taken), self.serving(None) as address:
            self.assertNotEqual(urlsplit(address).port, taken)
            self.assertEqual(self.ask(address, "/")[0], 200)


if __name__ == "__main__":
    unittest.main()
