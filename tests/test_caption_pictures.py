import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from reelskit.cli.app import main
from reelskit.project.caption_pictures import find, page_script
from reelskit.project.config import check_project, warnings
from reelskit.project.used_assets import linked_files
from support import FONT, scene, tiny_font, touch

PROJECT = Path("work/projects/reel")
PAGE = "work/projects/reel/film/index.html"
OWN = PROJECT / "assets/emoji"
SHARED = Path("work/assets/photos/emoji")


class PicturesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        main(["init", "reel"])

    def save(self, *texts: str) -> Path:
        items = [{"start": n, "end": n + 1, "text": text} for n, text in enumerate(texts)]
        return touch(PROJECT / "data/captions.json", json.dumps({"captions": items}).encode())

    def test_picture_of_the_project_replaces_a_shared_one(self) -> None:
        for file in (SHARED / "fire.svg", SHARED / "Star.PNG", OWN / "fire.png", OWN / "notes.txt"):
            touch(file)
        self.assertEqual(
            find(Path(), PROJECT),
            {"fire": f"{OWN.as_posix()}/fire.png", "star": f"{SHARED.as_posix()}/Star.PNG"},
        )
        self.assertEqual(find(Path(), None)["fire"], f"{SHARED.as_posix()}/fire.svg")

    def test_drawing_wins_over_a_photo_with_the_same_name(self) -> None:
        for file in ("fire.webp", "fire.png", "fire.svg"):
            touch(OWN / file)
            with self.subTest(file):
                self.assertEqual(find(Path(), PROJECT), {"fire": f"{OWN.as_posix()}/{file}"})

    def test_page_gets_the_addresses_of_its_pictures(self) -> None:
        self.assertEqual(page_script(Path.cwd(), PAGE), "")
        touch(OWN / "fire#1.svg")
        address = '{"fire#1": "/work/projects/reel/assets/emoji/fire%231.svg"}'
        self.assertEqual(page_script(Path.cwd(), PAGE), f"window.captionPictures = {address};")
        self.assertEqual(page_script(Path.cwd(), "work/projects/other/film/index.html"), "")

    def test_check_names_every_picture_without_a_file_once(self) -> None:
        self.save("Hot :fire: news", "More :fire: and :Star:")
        folders = "work/projects/reel/assets/emoji or in work/assets/photos/emoji"
        self.assertEqual(
            check_project(PROJECT),
            [
                f"captions.json: caption {n}: no picture for :{name}:, put {name}.svg, {name}.png or {name}.webp in "
                f"{folders}"
                for n, name in ((1, "fire"), (2, "star"))
            ],
        )
        touch(OWN / "Fire.svg")
        touch(SHARED / "star.webp")
        self.assertEqual(check_project(PROJECT), [])

    def test_text_film_says_that_it_shows_no_pictures(self) -> None:
        touch(Path(FONT), tiny_font("abcdefghijklmnopqrstuvwxyzH "))
        self.save("Hot :fire: *news*")
        (PROJECT / "data/motion.json").unlink()
        film = {"duration_s": 15, "size": [1080, 1920], "background": "#000000", "font": FONT}
        film |= {
            "scenes": [scene(end=15, text="Hot")],
            "captions": {"file": f"{PROJECT.as_posix()}/data/captions.json"},
        }
        touch(PROJECT / "data/film.json", json.dumps(film).encode())
        self.assertEqual(check_project(PROJECT), [])
        note = "captions.json: a text film shows no pictures in its captions, so it leaves out :fire:"
        self.assertEqual([text for text in warnings(PROJECT) if "captions" in text], [note])

    def test_shared_picture_counts_as_used_by_the_film(self) -> None:
        source = self.save("Hot :fire: news :star: at 10:30:45")
        self.assertEqual(linked_files([source], Path.cwd()), set())
        for name in ("fire.svg", "other.svg"):
            touch(SHARED / name)
        self.assertEqual(linked_files([source], Path.cwd()), {Path.cwd() / SHARED / "fire.svg"})
