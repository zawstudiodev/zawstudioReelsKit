import json
import tempfile
import unittest
from pathlib import Path

from reelskit.project import assets, from_photos
from reelskit.standards import MAX_DURATION_S, SLIDE_S


class FromPhotosTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / "trip"
        self.source.mkdir()

    def add(self, *names: str) -> None:
        for name in names:
            (self.source / name).write_bytes(name.encode())

    def make(self) -> from_photos.Slideshow:
        return from_photos.from_photos(self.source, self.root / "projects", "trip")

    def test_the_scenes_follow_the_names_as_people_read_them(self) -> None:
        self.add("10.jpg", "2.JPG", "a b#.png", "notes.txt", "old.heic")
        made = self.make()
        self.assertEqual([path.name for path in made.pictures], ["2.JPG", "10.jpg", "a b#.png"])
        self.assertEqual(made.left_out, ("old.heic",))
        scenes = (made.project / "film" / "scenes.js").read_text(encoding="utf-8")
        self.assertLess(scenes.index("2.JPG"), scenes.index("10.jpg"))
        self.assertIn("a%20b%23.png", scenes)
        motion = json.loads((made.project / "data" / "motion.json").read_text(encoding="utf-8"))
        self.assertEqual(motion["duration"], 3 * SLIDE_S)
        self.assertTrue((made.project / "film" / "index.html").is_file())

    def test_the_copies_are_noted_without_a_license(self) -> None:
        self.add("one.jpg")
        made = self.make()
        shared = made.pictures[0].parents[2]
        [record] = assets.load_manifest(shared)
        self.assertEqual((record.kind, record.path, record.license), ("photo", "photos/trip/one.jpg", ""))
        config = json.loads((made.project / "data" / "reel.json").read_text(encoding="utf-8"))
        self.assertEqual(config["content"], "slideshow")

    def test_a_folder_without_pictures_or_with_too_many_creates_nothing(self) -> None:
        cases = (((), "no pictures"), (tuple(f"{n}.jpg" for n in range(int(MAX_DURATION_S / SLIDE_S) + 1)), "at most"))
        for names, problem in cases:
            self.add(*names)
            with self.subTest(problem=problem), self.assertRaisesRegex(ValueError, problem):
                self.make()
            self.assertFalse((self.root / "projects").exists())


if __name__ == "__main__":
    unittest.main()
