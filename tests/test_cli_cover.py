import json
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.film.providers import FfmpegProvider
from reelskit.motion.safe_area import Moment, TextBox
from support import scene, touch
from test_cli_params import FILM, OUT, PROJECT, ParamsTestCase

SCENES = [scene(start=0, end=2, y=1800, text="Low"), scene(start=2, end=4, y=700, text="Middle")]


class CoverTestCase(ParamsTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.enterContext(mock.patch("reelskit.delivery.stills.export", side_effect=lambda _, out, **__: touch(out)))

    def cover(self, second: str) -> str:
        return self.run_film("cover", "--at", second, "--platform", "tiktok")


class TextFilmCoverTests(CoverTestCase):
    def setUp(self) -> None:
        super().setUp()
        (PROJECT / "data" / "motion.json").unlink()
        touch(Path("Main.ttf"))
        self.write()
        self.enterContext(mock.patch.object(FfmpegProvider, "available", return_value=True))
        self.enterContext(mock.patch.object(FfmpegProvider, "still", side_effect=self.draw_still))

    @staticmethod
    def draw_still(*arguments: Any) -> None:
        touch(arguments[3])

    def write(self, **changes: Any) -> None:
        touch(PROJECT / "data" / "film.json", json.dumps(FILM | {"scenes": SCENES} | changes).encode())

    def test_covered_text_of_the_moment_is_named_and_the_file_has_the_platform(self) -> None:
        output = self.cover("1")
        self.assertIn("film.json: scene 1: bottom edge", output)
        self.assertNotIn("scene 2", output)
        self.assertTrue((OUT / "cover.tiktok.png").is_file())
        self.assertFalse((OUT / "cover.png").exists())

    def test_text_that_is_not_covered_gives_no_warning(self) -> None:
        self.assertNotIn("scene", self.cover("3"))

    def test_platform_picks_a_shape_that_it_takes(self) -> None:
        touch(PROJECT / "data" / "reel.json", b'{"format": "16:9"}')
        self.write(scenes=[scene(end=4, y=300)], size=[1920, 1080])
        self.run_film("cover", "--at", "1", "--platform", "pinterest")
        self.assertTrue((OUT / "cover.9x16.pinterest.png").is_file())


class AnimatedFilmCoverTests(CoverTestCase):
    def test_covered_text_of_the_page_is_named(self) -> None:
        moment = Moment(1, (TextBox("title", "Sale", 200, 1800, 600, 1900),))
        with mock.patch("reelskit.cli.safe_area.survey", return_value=moment):
            self.assertIn('"Sale" leaves the safe area', self.cover("1"))


if __name__ == "__main__":
    unittest.main()
