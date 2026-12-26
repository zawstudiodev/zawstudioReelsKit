import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from reelskit.download import DownloadError
from reelskit.integrations import pexels
from reelskit.project import stock
from reelskit.project.assets import load_manifest, verify
from reelskit.schema import SpecError
from stand_in_server import Answer, StandInServer, stand_in
from support import touch

LINK = "https://www.pexels.com/video/hot-coffee-1234/"
CLIP = stock.StockId(pexels.VIDEO, 1234)


class IdTests(unittest.TestCase):
    def test_id_and_address_of_a_page_name_the_same_file(self) -> None:
        for text in (
            "pexels-video-1234",
            LINK,
            "https://www.pexels.com/video/1234/",
            "https://www.pexels.com/pl-pl/video/hot-coffee-1234?ref=a#b",
        ):
            with self.subTest(text=text):
                self.assertEqual(stock.read_id(text), CLIP)
        self.assertEqual(str(stock.read_id("https://www.pexels.com/photo/coffee-7/")), "pexels-photo-7")

    def test_other_text_is_refused(self) -> None:
        for text in (
            "1234",
            "pexels-video-../7",
            "pexels-video-",
            "https://www.pexels.com.example/video/a-1/",
            "https://www.pexels.com/search/videos/coffee/",
            "http://www.pexels.com/video/a-1/",
        ):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "is not an ID from `reels stock search`"):
                stock.read_id(text)


class TermsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_terms_are_new_until_a_person_agrees(self) -> None:
        self.assertFalse(stock.terms_seen(self.root))
        stock.remember_terms(self.root)
        self.assertTrue(stock.terms_seen(self.root))
        saved = json.loads((self.root / stock.TERMS_FILE).read_text(encoding="utf-8"))
        self.assertEqual(saved["Pexels"]["agreed_on"], date.today().isoformat())

    def test_changed_terms_are_shown_again(self) -> None:
        stock.remember_terms(self.root)
        with mock.patch.object(pexels, "TERMS_UPDATED", "2027-01-01"):
            self.assertFalse(stock.terms_seen(self.root))


class AddTests(unittest.TestCase):
    def setUp(self) -> None:
        self.assets = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server: StandInServer = self.enterContext(stand_in())
        self.server.answers = {"/a.mp4": b"clip"}
        author = ("Ada Nowak", "https://www.pexels.com/@ada-nowak")
        self.item = pexels.Item(pexels.VIDEO, 1234, "hot coffee", *author, LINK, 2160, 3840, 14, "")
        self.original = pexels.Original(f"{self.server.address}/a.mp4", ".mp4", 1080, 1920)

    def test_entry_has_everything_about_the_file(self) -> None:
        record = stock.add(self.assets, self.item, self.original)
        self.assertEqual((self.assets / "video/pexels-1234.mp4").read_bytes(), b"clip")
        self.assertEqual((record.id, record.kind, record.path), ("video-pexels-1234", "video", "video/pexels-1234.mp4"))
        self.assertEqual((record.license, record.source), ("Pexels License", LINK))
        self.assertEqual(
            record.extra,
            {
                "title": "hot coffee",
                "author": "Ada Nowak",
                "author_link": "https://www.pexels.com/@ada-nowak",
                "downloaded": date.today().isoformat(),
            },
        )
        records = load_manifest(self.assets)
        self.assertEqual((records, verify(self.assets, records)), ([record], []))

    def test_saved_file_is_found_under_its_new_name(self) -> None:
        self.assertIsNone(stock.find_saved(self.assets, CLIP))
        record = stock.add(self.assets, self.item, self.original)
        self.assertEqual(stock.find_saved(self.assets, CLIP), record)
        self.assertIsNone(stock.find_saved(self.assets, stock.StockId(pexels.PHOTO, 1234)))
        (self.assets / record.path).unlink()
        self.assertIsNone(stock.find_saved(self.assets, CLIP))

    def test_file_of_a_person_is_not_replaced(self) -> None:
        own = touch(self.assets / "video/pexels-1234.mp4", b"own")
        with self.assertRaisesRegex(FileExistsError, "^video/pexels-1234.mp4 is there already"):
            stock.add(self.assets, self.item, self.original)
        self.assertEqual((own.read_bytes(), self.server.requests), (b"own", []))

    def test_no_file_stays_without_an_entry(self) -> None:
        touch(self.assets / "manifest.json", b"[]")
        with self.assertRaises(SpecError):
            stock.add(self.assets, self.item, self.original)
        self.server.answers = {"/a.mp4": Answer(b"cl", promised=4)}
        with self.assertRaises(DownloadError):
            stock.add(self.assets, self.item, self.original)
        self.assertEqual(list((self.assets / "video").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
