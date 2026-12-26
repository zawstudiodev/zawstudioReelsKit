import os
import unittest
from typing import Any
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from pexels_answers import KEY, answer, one, photo, video
from reelskit.download import DownloadError
from reelskit.integrations import pexels
from reelskit.integrations.tokens import Token, TokenError
from stand_in_server import Answer, StandInServer, stand_in

TOKEN = Token("pexels", KEY)


class PexelsTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.server: StandInServer = self.enterContext(stand_in())
        self.enterContext(mock.patch.object(pexels, "API", self.server.address))


class SearchTests(PexelsTestCase):
    def search(self, kind: str, **items: object) -> pexels.Results:
        path = "/search?" if kind == pexels.PHOTO else "/videos/search?"
        address = f"{path}query=hot+coffee+%26+milk&per_page=15&page=2&orientation=portrait"
        self.server.answers = {address: answer(31, **items)}
        return pexels.search(TOKEN, "hot coffee & milk", kind, "portrait", 2)

    def test_photo_has_its_author_and_the_address_of_its_page(self) -> None:
        found = self.search(pexels.PHOTO, photos=[photo(self.server)])
        self.assertEqual((found.total, len(found.items)), (31, 1))
        item = found.items[0]
        self.assertEqual((item.kind, item.number, item.title), ("photo", 7, "Coffee with milk"))
        self.assertEqual((item.author, item.author_link), ("Ada Nowak", "https://www.pexels.com/@ada-nowak"))
        self.assertEqual(item.link, "https://www.pexels.com/photo/coffee-with-milk-7/")
        self.assertEqual((item.width, item.height, item.seconds), (3000, 4500, 0))

    def test_clip_gets_its_title_from_its_address(self) -> None:
        item = self.search(pexels.VIDEO, videos=[video(self.server)]).items[0]
        self.assertEqual((item.kind, item.number, item.title, item.seconds), ("video", 1234, "hot coffee", 14))
        self.assertEqual(item.author, "Ada Nowak")

    def test_one_request_with_the_key_in_its_header(self) -> None:
        self.search(pexels.VIDEO, videos=[])
        [(path, headers)] = self.server.requests
        self.assertEqual(headers["Authorization"], KEY)
        self.assertNotIn(KEY, path)

    def test_orientation_can_stay_open(self) -> None:
        with self.assertRaises(DownloadError):
            pexels.search(TOKEN, "kawa", pexels.PHOTO)
        query = parse_qs(urlsplit(self.server.paths[0]).query)
        self.assertEqual(query, {"query": ["kawa"], "per_page": ["15"], "page": ["1"]})

    def test_text_that_could_change_a_terminal_is_cleaned_or_refused(self) -> None:
        item = self.search(pexels.PHOTO, photos=[photo(self.server, alt="a\x1b[2Jb\nc")]).items[0]
        self.assertNotIn("\x1b", item.title)
        self.assertNotIn("\n", item.title)
        with self.assertRaisesRegex(pexels.StockError, "cannot read"):
            self.search(pexels.PHOTO, photos=[photo(self.server, url="https://www.pexels.com/\x1b[2J")])


class FindTests(PexelsTestCase):
    def find_video(self, **changes: Any) -> pexels.Original:
        self.server.answers = {"/videos/videos/1234": one(video(self.server, **changes))}
        return pexels.find(TOKEN, pexels.VIDEO, 1234)[1]

    def test_smallest_clip_that_fills_the_frame_is_chosen(self) -> None:
        original = self.find_video()
        self.assertEqual((original.width, original.height, original.file_type), (1080, 1920, ".mp4"))
        self.assertEqual(original.address, f"{self.server.address}/files/1080.mp4")

    def test_largest_clip_is_chosen_when_none_fills_the_frame(self) -> None:
        files = video(self.server)["video_files"]
        self.assertEqual(self.find_video(video_files=[files[0], files[1], files[4]]).width, 540)
        self.assertEqual(self.find_video(video_files=[files[1]]).width, 640)

    def test_photo_is_downloaded_in_its_original_size(self) -> None:
        self.server.answers = {"/photos/7": one(photo(self.server))}
        item, original = pexels.find(TOKEN, pexels.PHOTO, 7)
        self.assertEqual((item.author, original.file_type), ("Ada Nowak", ".jpeg"))
        self.assertEqual(original.address, f"{self.server.address}/photos/7/pexels-photo-7.jpeg")

    def test_unknown_number_is_named(self) -> None:
        with self.assertRaisesRegex(pexels.StockError, "^Pexels has no video with the number 9$"):
            pexels.find(TOKEN, pexels.VIDEO, 9)

    def test_file_without_an_author_or_of_another_type_is_refused(self) -> None:
        gif = {"original": f"{self.server.address}/a.html", "medium": f"{self.server.address}/a.jpeg"}
        for changes in (
            {"photographer": " "},
            {"photographer_url": None},
            {"src": gif},
            {"url": "/photo/7"},
            {"id": None},
        ):
            self.server.answers = {"/photos/7": one(photo(self.server, **changes))}
            with self.subTest(changes=changes), self.assertRaisesRegex(pexels.StockError, "cannot read"):
                pexels.find(TOKEN, pexels.PHOTO, 7)
        for files in ([], [{"file_type": "video/mp4"}], None):
            with self.subTest(files=files), self.assertRaisesRegex(pexels.StockError, "cannot read"):
                self.find_video(video_files=files)


class RefusalTests(PexelsTestCase):
    def message(self, content: Answer | bytes) -> str:
        self.server.answers = {"/photos/7": content}
        with self.assertRaises((pexels.StockError, DownloadError)) as caught:
            pexels.find(TOKEN, pexels.PHOTO, 7)
        self.assertNotIn(KEY, str(caught.exception))
        return str(caught.exception)

    def test_answer_of_the_library_is_explained(self) -> None:
        for content, text in (
            (Answer(status=401), "did not accept the key"),
            (Answer(status=403), "did not accept the key"),
            (Answer(status=429), "accepts no more requests"),
            (Answer(status=500), "status 500"),
            (b"<html>", "cannot read"),
            (b"[" * 100_000, "cannot read"),
            (b"[]", "cannot read"),
        ):
            with self.subTest(text=text):
                self.assertIn(text, self.message(content))

    def test_no_request_is_repeated(self) -> None:
        self.message(Answer(status=429))
        self.assertEqual(self.server.paths, ["/photos/7"])

    def test_key_does_not_follow_a_redirect_to_another_host(self) -> None:
        with stand_in() as other:
            other.answers = {"/photos/7": one(photo(self.server))}
            self.server.answers = {"/photos/7": Answer(status=302, headers={"Location": f"{other.address}/photos/7"})}
            pexels.find(TOKEN, pexels.PHOTO, 7)
            [(_, headers)] = other.requests
        self.assertNotIn(KEY, headers.values())


class KeyTests(unittest.TestCase):
    def key(self, **environ: str) -> Token:
        with mock.patch.dict(os.environ, environ, clear=True):
            return pexels.key()

    def test_key_comes_from_the_environment(self) -> None:
        self.assertEqual(self.key(REELS_PEXELS_TOKEN=KEY).value, KEY)

    def test_missing_key_names_the_variable_and_the_page_with_keys(self) -> None:
        with self.assertRaisesRegex(TokenError, "REELS_PEXELS_TOKEN.*https://www.pexels.com/api/$"):
            self.key()

    def test_broken_key_is_not_shown(self) -> None:
        for value in (f"{KEY}\n{KEY}", f"{KEY} x", f"{KEY}ż"):
            with self.subTest(value=value), self.assertRaises(TokenError) as caught:
                self.key(REELS_PEXELS_TOKEN=value)
            self.assertNotIn(KEY, str(caught.exception))


class TermsTests(unittest.TestCase):
    def test_terms_link_to_their_pages_and_name_their_date(self) -> None:
        for text in (
            "https://www.pexels.com/license/",
            "https://www.pexels.com/terms-of-service/",
            pexels.TERMS_UPDATED,
        ):
            self.assertIn(text, pexels.TERMS)


if __name__ == "__main__":
    unittest.main()
