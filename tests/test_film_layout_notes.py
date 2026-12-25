import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.film.clips import Source
from reelskit.film.layout_notes import covered_focus
from support import film_spec, scene

WHOLE = {"name": "picture-in-picture"}


class CoveredFocusTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.which = self.enterContext(mock.patch("shutil.which", return_value="ffprobe"))
        self.source = Source(Path("a.mp4"), (1080, 1920), 10, shape=9 / 16)
        self.enterContext(mock.patch("reelskit.film.layout_notes.read_source", side_effect=lambda _: self.source))

    def notes(self, focus: list[float] | None, **layout: Any) -> list[str]:
        slots = [{"file": "a.mp4", "focus": focus, "fit": layout.pop("fit", "cover")}, {"file": "b.mp4"}]
        shown = scene(start=0, end=4, layout=WHOLE | layout | {"slots": slots})
        return covered_focus(film_spec(scenes=[scene(), shown]), self.root)

    def test_point_under_the_interface_is_named_with_its_time(self) -> None:
        self.assertEqual(
            self.notes([0.5, 0.9]),
            [
                "scene 2, slot 1: from 0 s on the focus point is at y 1728, under the interface of the app. Correct "
                "the focus, or choose another layout, area or place"
            ],
        )
        self.assertEqual([self.notes(focus) for focus in (None, [0.5, 0.15], [0.5, 0.65])], [[], [], []])

    def test_picture_with_space_to_move_comes_out_of_the_covered_zone(self) -> None:
        self.assertEqual(self.notes([0.5, 0.9], name="top-bottom"), [])

    def test_every_layout_of_the_scene_counts(self) -> None:
        change = {"start": 1.5, "name": "picture-in-picture"}
        notes = self.notes([0.5, 0.05], name="top-bottom", changes=[change])
        self.assertEqual([note.split(",")[1][:34] for note in notes], [" slot 1: from 1.5 s on the focus p"])

    def test_whole_picture_is_measured_in_its_own_shape(self) -> None:
        self.source = Source(Path("a.mp4"), (1920, 1080), 10, shape=16 / 9)
        self.assertEqual(self.notes([0.5, 0.95], fit="contain"), [])

    def test_nothing_is_measured_without_ffprobe(self) -> None:
        self.which.return_value = None
        self.assertEqual(self.notes([0.5, 0.9]), [])
