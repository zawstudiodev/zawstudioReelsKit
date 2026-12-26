import contextlib
import io
import json
import re
import shutil
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from typing import Any

from support import ROOT, load_script, touch

gallery = load_script("gallery")

FONT = {"name": "Archivo Black", "license": "SIL Open Font License 1.1", "link": "https://example.com/font"}
ENTRY: dict[str, Any] = {
    "title": "Coffee & cake",
    "author": "Ola",
    "consent": True,
    "engine": "motion",
    "length_s": 5,
    "source": "https://example.com/source",
    "alt": "A cup on a table.",
    "licenses": {"music": [], "fonts": [FONT], "pictures": []},
}


class GalleryTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.add("coffee")

    def add(self, name: str, **changes: Any) -> None:
        for suffix in (".jpg", ".webp"):
            shutil.copyfile(ROOT / f"site/gallery/text-film{suffix}", self.folder / f"{name}{suffix}")
        touch(self.folder / f"{name}.json", json.dumps(ENTRY | changes).encode())

    def problems(self, **changes: Any) -> str:
        self.add("coffee", **changes)
        return "\n".join(gallery.read_gallery(self.folder)[1])

    def run_script(self, action: str) -> tuple[int, str, str]:
        with contextlib.redirect_stdout(io.StringIO()) as output, contextlib.redirect_stderr(io.StringIO()) as errors:
            code = gallery.main([action, "--folder", str(self.folder)])
        return code, output.getvalue(), errors.getvalue()


class EntryTests(GalleryTests):
    def test_gallery_of_the_repository_starts_with_the_examples(self) -> None:
        films, problems = gallery.read_gallery(ROOT / "site/gallery")
        self.assertEqual(problems, [])
        self.assertGreaterEqual(len(films), 5)
        examples = {name: film for name, film in films.items() if film.source.endswith(f"/examples/{name}")}
        self.assertLessEqual({"text-film", "animated-film", "gsap-film", "anime-film"}, examples.keys())
        for name, film in examples.items():
            reel = json.loads((ROOT / "examples" / name / "data/reel.json").read_text(encoding="utf-8"))
            self.assertEqual(film.length_s, reel["duration_s"], name)

    def test_a_complete_entry_passes(self) -> None:
        self.assertEqual(self.problems(), "")
        self.assertEqual(self.problems(film="https://example.com/film"), "")

    def test_every_material_needs_a_license(self) -> None:
        for material in gallery.MATERIALS:
            for text in ("", " ", "Unknown", "TODO", "[to be completed]"):
                licenses = ENTRY["licenses"] | {material: [FONT | {"license": text}]}
                with self.subTest(material=material, text=text):
                    self.assertIn(f"licenses.{material} item 1 has no license", self.problems(licenses=licenses))
            rest = {key: value for key, value in ENTRY["licenses"].items() if key != material}
            with self.subTest(material=material):
                self.assertIn(f"missing fields: {material}", self.problems(licenses=rest))
        self.assertIn(
            "link that starts with https://",
            self.problems(licenses={**ENTRY["licenses"], "fonts": [FONT | {"link": ""}]}),
        )

    def test_an_entry_without_licenses_or_consent_is_refused(self) -> None:
        for name in ("licenses", "consent"):
            self.add("coffee")
            rest = {key: value for key, value in ENTRY.items() if key != name}
            touch(self.folder / "coffee.json", json.dumps(rest).encode())
            with self.subTest(name=name):
                self.assertIn(f"missing fields: {name}", "\n".join(gallery.read_gallery(self.folder)[1]))
        self.assertIn("consent must be true", self.problems(consent=False))

    def test_wrong_fields_are_named(self) -> None:
        wrong = {
            "title": "x" * 81,
            "author": " ",
            "engine": "gif",
            "length_s": 0,
            "source": "http://example.com",
            "alt": "x" * 301,
        }
        found = self.problems(**wrong, film="javascript:alert(1)")
        for text in (
            "title is longer",
            "author is empty",
            "engine must be",
            "length_s must",
            "source must",
            "alt is longer",
            "film must",
        ):
            self.assertIn(f"coffee.json: {text}", found)
        for address in ("https://", "https://[", "https://user:pass@example.com", "//example.com"):
            with self.subTest(address=address):
                self.assertIn("source must be a link", self.problems(source=address))

    def test_a_name_that_needs_escaping_is_refused(self) -> None:
        self.add("My film")
        self.assertIn("My film.json: the name may have only", "\n".join(gallery.read_gallery(self.folder)[1]))


class PictureTests(GalleryTests):
    def test_too_large_files_are_refused(self) -> None:
        for suffix, limit in ((".jpg", 200_000), (".webp", 500_000)):
            self.assertEqual(gallery.MAX_FILE_BYTES[suffix], limit)
            self.add("coffee")
            path = self.folder / f"coffee{suffix}"
            content = path.read_bytes()
            path.write_bytes(content.ljust(limit, b"\0"))
            self.assertEqual(gallery.read_gallery(self.folder)[1], [])
            path.write_bytes(content.ljust(limit + 1, b"\0"))
            with self.subTest(suffix=suffix):
                self.assertIn(f"the limit is {limit // 1000} kB", "\n".join(gallery.read_gallery(self.folder)[1]))

    def test_missing_and_wrong_pictures_are_refused(self) -> None:
        (self.folder / "coffee.jpg").unlink()
        shutil.copyfile(ROOT / "site/gallery/text-film.jpg", self.folder / "coffee.webp")
        found = gallery.read_gallery(self.folder)[1]
        self.assertEqual(
            found, ["coffee.json: coffee.jpg is missing", "coffee.json: coffee.webp is not a WEBP picture"]
        )

    def test_a_picture_must_be_upright_and_small(self) -> None:
        self.assertEqual((gallery.MAX_PREVIEW_WIDTH, gallery.SHAPE), (720, (9, 16)))
        jpeg = (self.folder / "coffee.jpg").read_bytes()
        frame = re.search(rb"\xff[\xc0-\xc2]\x00.\x08(.{4})", jpeg, re.DOTALL)
        assert frame is not None
        for size in ((1080, 1920), (720, 720)):
            pixels = size[1].to_bytes(2) + size[0].to_bytes(2)
            touch(self.folder / "coffee.jpg", jpeg[: frame.start(1)] + pixels + jpeg[frame.end(1) :])
            with self.subTest(size=size):
                self.assertIn(f"coffee.jpg is {size[0]} x {size[1]} px", gallery.read_gallery(self.folder)[1][0])

    def test_files_without_an_entry_are_refused(self) -> None:
        touch(self.folder / "film.mp4")
        touch(self.folder / "index.html")
        self.assertEqual(gallery.read_gallery(self.folder)[1], ["film.mp4: does not belong to an entry"])


class PageTests(GalleryTests):
    def test_page_loads_nothing_from_other_servers(self) -> None:
        films, _ = gallery.read_gallery(ROOT / "site/gallery")
        page = gallery.gallery_page(films)
        self.assertNotRegex(page, r"(?i)<(script|link|iframe|video|audio|object|embed)\b|\son\w+=|@import|url\(")
        pictures = re.findall(r'src="([^"]*)"', page)
        self.assertEqual(sorted(pictures), sorted(f"{name}{suffix}" for name in films for suffix in (".jpg", ".webp")))
        self.assertIn("default-src 'none'; img-src 'self'", page)
        self.assertEqual(page.count("<article"), len(films))
        self.assertEqual(len(re.findall(r'<img [^>]*alt="[^"]+"', page)), 2 * len(films))

    def test_texts_of_an_entry_cannot_add_markup(self) -> None:
        text = '"><script>alert(1)</script>'
        item = FONT | {"name": text, "license": text, "link": f"https://example.com/{text}"}
        self.add(
            "coffee",
            title=text,
            author=text,
            alt=text,
            source=f"https://example.com/{text}",
            licenses={**ENTRY["licenses"], "music": [item]},
        )
        films, problems = gallery.read_gallery(self.folder)
        self.assertEqual(problems, [])
        self.assertNotIn("<script", gallery.gallery_page(films))
        named = {"coffee": replace(films["coffee"], title="$films & cake")}
        self.assertIn("$films &amp; cake", gallery.gallery_page(named))

    def test_card_shows_engine_length_licenses_and_links(self) -> None:
        self.add("coffee", length_s=7.5, film="https://example.com/film")
        card = gallery.film_card("coffee", gallery.read_film(self.folder / "coffee.json"))
        for text in (
            "Coffee &amp; cake",
            "Ola · Motion · 7.5 s",
            'href="https://example.com/source"',
            'href="https://example.com/film"',
        ):
            self.assertIn(text, card)
        self.assertIn(
            '<li>Fonts: Archivo Black (<a href="https://example.com/font">SIL Open Font License 1.1</a>)</li>', card
        )
        self.assertIn("<li>Music: none used</li>", card)

    def test_build_writes_the_page_only_when_every_entry_is_right(self) -> None:
        self.assertEqual(self.run_script("check")[0], 0)
        self.assertFalse((self.folder / "index.html").exists())
        self.assertEqual(self.run_script("build")[0], 0)
        self.assertIn("Coffee &amp; cake", (self.folder / "index.html").read_text(encoding="utf-8"))
        (self.folder / "index.html").unlink()
        self.add("coffee", consent=False)
        code, _, errors = self.run_script("build")
        self.assertEqual((code, (self.folder / "index.html").exists()), (1, False))
        self.assertIn("[!!] coffee.json: consent must be true", errors)


class DocumentationTests(unittest.TestCase):
    def test_guide_shows_a_right_entry_and_the_limits(self) -> None:
        text = (ROOT / "docs/gallery.md").read_text(encoding="utf-8")
        example = re.search(r"```json\n(.+?)```", text, re.DOTALL)
        assert example is not None
        self.assertEqual(
            json.loads(example[1]), json.loads((ROOT / "site/gallery/gsap-film.json").read_text(encoding="utf-8"))
        )
        for limit in gallery.MAX_FILE_BYTES.values():
            self.assertIn(f"| {limit // 1000} kB, {gallery.MAX_PREVIEW_WIDTH} px of width |", text)
        self.assertIn(f"at most {gallery.MAX_TITLE_LENGTH} characters", text)
        self.assertIn(f"at most {gallery.MAX_ALT_LENGTH} characters", text)

    def test_site_links_to_the_gallery_and_the_workflow_builds_it(self) -> None:
        self.assertIn('href="gallery/"', (ROOT / "site/index.html").read_text(encoding="utf-8"))
        self.assertIn(
            "python scripts/gallery.py build", (ROOT / ".github/workflows/pages.yml").read_text(encoding="utf-8")
        )
