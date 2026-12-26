import argparse
import unittest
from pathlib import Path

from reelskit.cli import overlay
from reelskit.motion.overlay import OVERLAYS

MOTION, FILM = Path("reel/data/motion.json"), Path("reel/data/film.json")


def options(transparent: bool = True, kind: str | None = None, keep: bool = False) -> argparse.Namespace:
    return argparse.Namespace(transparent=transparent, format=kind, keep=keep)


class ChoiceTests(unittest.TestCase):
    def test_usual_film_is_no_overlay(self) -> None:
        self.assertIsNone(overlay.choose(options(transparent=False), FILM))

    def test_format_for_editors_is_the_default(self) -> None:
        self.assertEqual(overlay.choose(options(), MOTION), OVERLAYS["mov"])
        self.assertEqual(overlay.choose(options(kind="png"), MOTION), OVERLAYS["png"])

    def test_options_that_do_not_fit_are_refused(self) -> None:
        for args, path, message in (
            (options(transparent=False, kind="webm"), MOTION, "--format works only with --transparent"),
            (options(), FILM, "--transparent works only with motion.json"),
            (options(keep=True), MOTION, "remove --transparent"),
        ):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                overlay.choose(args, path)


class NameTests(unittest.TestCase):
    def test_name_must_fit_the_format(self) -> None:
        for kind, name in ((None, "a.mov"), (OVERLAYS["mov"], "a.mp4"), (OVERLAYS["webm"], "a.mov")):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "--out must end with"):
                overlay.require_name(Path(name), kind)

    def test_folder_of_pictures_can_have_any_name(self) -> None:
        overlay.require_name(Path("title"), OVERLAYS["png"])
