import json
import tempfile
import unittest
from pathlib import Path

from reelskit.film.guide_files import FOLLOW, GUIDED_FITS, ZOOM, load
from reelskit.film.screen_zoom import Recording
from reelskit.film.subject_path import Subject
from support import SCREEN, touch, zoom_point

PLACE = {"time": 1, "x": 0.5, "y": 0.5}


class GuideFilesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name, point in (("zoom.json", zoom_point(1)), ("reframe.json", PLACE)):
            touch(self.folder / name, json.dumps({"clips": [{"file": SCREEN, "points": [point]}]}).encode())

    def test_every_fit_has_its_own_file(self) -> None:
        files = load(self.folder, {ZOOM, FOLLOW, "cover"})
        self.assertEqual([type(files.guide(SCREEN, fit)) for fit in GUIDED_FITS], [Recording, Subject])
        self.assertIsNone(files.guide(SCREEN, "cover"))
        self.assertIsNone(files.guide("other.mp4", FOLLOW))

    def test_only_the_needed_files_are_read(self) -> None:
        touch(self.folder / "zoom.json", b"{")
        files = load(self.folder, {FOLLOW})
        self.assertIsNone(files.guide(SCREEN, ZOOM))
        self.assertIsInstance(files.guide(SCREEN, FOLLOW), Subject)
        with self.assertRaisesRegex(ValueError, r"zoom\.json"):
            load(self.folder, {ZOOM})
