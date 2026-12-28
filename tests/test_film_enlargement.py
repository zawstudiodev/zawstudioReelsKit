from __future__ import annotations

import contextlib
import struct
import tempfile
import unittest
import unittest.mock as mock
from pathlib import Path

from reelskit.delivery.profiles import SIZES, VERTICAL
from reelskit.delivery.settings import planned_size
from reelskit.film.clips import Source
from reelskit.film.enlargement import enlargement_notes
from support import FONT, film_spec, touch


def png(width: int, height: int) -> bytes:
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I4sII", 13, b"IHDR", width, height) + bytes(5)


def scene(**clip: object) -> dict[str, object]:
    return {"start": 0, "end": 5, "clip": {"file": "clip.mp4"} | clip}


class EnlargementTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(contextlib.chdir(self.root))

    def notes(self, video: tuple[int, int], size: str = "1080p", **changes: object) -> list[str]:
        source = Source(Path("clip.mp4"), size=video, duration=9)
        with (
            mock.patch("reelskit.film.enlargement.shutil.which", return_value="ffprobe"),
            mock.patch("reelskit.film.enlargement.read_source", return_value=source),
        ):
            return enlargement_notes(film_spec(**changes), self.root, SIZES[size])

    def test_clip_that_covers_the_frame(self) -> None:
        self.assertEqual(self.notes((1080, 1920), scenes=[scene()]), [])
        self.assertEqual(
            self.notes((1920, 1080), scenes=[scene()]),
            ["clip.mp4 is enlarged 1.8 times at 1080p and looks soft, use a larger file"],
        )
        self.assertIn("2.0 times at 4k", self.notes((1080, 1920), "4k", scenes=[scene()])[0])

    def test_whole_clip_inside_the_frame(self) -> None:
        self.assertEqual(self.notes((1920, 1080), scenes=[scene(fit="contain")]), [])

    def test_logo_and_fill_image_are_named_once(self) -> None:
        touch(self.root / "logo.png", png(100, 50))
        touch(self.root / "back.png", png(540, 960))
        logo = {"x": 0, "y": 0, "w": 300}
        scenes = [
            scene(fit="contain", fill="image", fill_image="back.png") | {"logo": logo | {"w": 100}},
            {"start": 5, "end": 9, "text": "a", "size": 60, "y": 100, "logo": logo, "font": FONT},
        ]
        self.assertCountEqual(
            self.notes((1080, 1920), scenes=scenes, logo="logo.png"),
            [
                "back.png is enlarged 2.0 times at 1080p and looks soft, use a larger file",
                "logo.png is enlarged 3.0 times at 1080p and looks soft, use a larger file",
            ],
        )

    def test_size_of_reel_json_or_of_the_platform(self) -> None:
        self.assertEqual(planned_size({"resolution": "4k"}, VERTICAL).name, "4k")
        self.assertEqual(planned_size({}, VERTICAL).name, "1080p")
        self.assertEqual(planned_size({"platform": "x"}, VERTICAL).name, "720p")
