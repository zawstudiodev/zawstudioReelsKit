from __future__ import annotations

import sys
import unittest

from reelskit import standards
from reelskit.work_folder import work_folder
from support import ROOT

sys.path.insert(0, str(ROOT / "scripts"))

import gallery

FOLDER = ROOT / "site" / "gallery"


class GalleryTests(unittest.TestCase):
    def entry(self, **changes: object) -> dict[str, object]:
        return {
            "title": "A <film>",
            "author": "someone",
            "engine": "motion",
            "length_s": 4,
            "source": "https://example.com/film",
            "preview": "film.webp",
            "consent": True,
            "licenses": {"music": "none", "fonts": "none", "pictures": "own, CC0"},
        } | changes

    def test_the_committed_page_has_five_good_entries(self) -> None:
        entries, errors = gallery.load(FOLDER)
        self.assertEqual(errors, [])
        self.assertGreaterEqual(len(entries), 5)
        self.assertEqual((ROOT / "site" / "gallery.html").read_text(encoding="utf-8"), gallery.page(entries))

    def test_refuses_a_missing_license_or_consent_and_a_large_file(self) -> None:
        with work_folder() as previews:
            (previews / "film.webp").write_bytes(b"x")
            self.assertEqual(gallery.problems(self.entry(), previews), [])
            self.assertTrue(gallery.problems(self.entry(licenses={"music": "none"}), previews))
            self.assertTrue(gallery.problems(self.entry(consent=False), previews))
            self.assertTrue(gallery.problems(self.entry(preview="../film.webp"), previews))
            (previews / "film.webp").write_bytes(bytes(standards.GALLERY_MAX_PREVIEW_BYTES + 1))
            self.assertTrue(gallery.problems(self.entry(), previews))

    def test_texts_of_an_entry_are_escaped(self) -> None:
        self.assertIn("A &lt;film&gt;", gallery.page([self.entry()]))

    def test_the_page_loads_nothing_from_other_servers(self) -> None:
        content = (ROOT / "site" / "gallery.html").read_text(encoding="utf-8")
        self.assertNotIn("<script", content)
        self.assertNotIn('src="http', content)


if __name__ == "__main__":
    unittest.main()
