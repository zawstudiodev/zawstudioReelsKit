import tempfile
import unittest
from pathlib import Path

from reelskit.delivery.picture_folder import replacing_folder

PICTURES = "frame-*.png"


class ReplacingFolderTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.out = self.root / "out/title.frames"

    def names(self) -> list[str]:
        return sorted(str(file.relative_to(self.out.parent).as_posix()) for file in self.out.parent.rglob("*"))

    def save(self, *names: str) -> None:
        with replacing_folder(self.out, PICTURES) as folder:
            for name in names:
                (folder / name).touch()

    def test_shorter_film_leaves_no_old_picture(self) -> None:
        self.save("frame-00000.png", "frame-00001.png")
        self.save("frame-00000.png")
        self.assertEqual(self.names(), ["title.frames", "title.frames/frame-00000.png"])

    def test_old_pictures_survive_a_failure(self) -> None:
        self.save("frame-00000.png")
        with self.assertRaisesRegex(RuntimeError, "stopped"), replacing_folder(self.out, PICTURES) as folder:
            (folder / "frame-00007.png").touch()
            raise RuntimeError("stopped")
        self.assertEqual(self.names(), ["title.frames", "title.frames/frame-00000.png"])

    def test_folder_with_other_files_is_refused(self) -> None:
        self.out.mkdir(parents=True)
        (self.out / "holiday.png").touch()
        with self.assertRaisesRegex(ValueError, "it holds other files such as holiday.png: choose another --out"):
            self.save("frame-00000.png")
        self.assertEqual(self.names(), ["title.frames", "title.frames/holiday.png"])

    def test_file_is_refused(self) -> None:
        self.out.parent.mkdir()
        self.out.touch()
        with self.assertRaisesRegex(ValueError, "it is a file: choose another --out"):
            self.save("frame-00000.png")

    def test_folder_can_hold_files_of_several_kinds(self) -> None:
        for _ in range(2):
            with replacing_folder(self.out, "*.otio", "shot-*.mp4") as folder:
                (folder / "reel.otio").touch()
                (folder / "shot-01.mp4").touch()
        with self.assertRaisesRegex(ValueError, "other files such as reel.otio"):
            self.save("frame-00000.png")
