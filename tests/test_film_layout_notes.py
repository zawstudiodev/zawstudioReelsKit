import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.film.clips import Source
from reelskit.film.layout_notes import covered_focus
from support import SCREEN, film_spec, followed_film, scene, zoom_point, zoomed_film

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

    def test_point_of_a_camera_is_named_with_its_time(self) -> None:
        self.source = Source(Path("a.mp4"), (1920, 1080), 10, shape=16 / 9)
        clip = {"file": SCREEN, "fit": "zoom"}
        shown = {"start": 1, "end": 5, "clip": clip}
        note = (
            "at 2.5 s the zoom shows its point at y 192, under the interface of the app. Zoom in more, or show the "
            "clip in a layout, for example window"
        )
        high = [zoom_point(1), zoom_point(1.5, y=0.1, zoom=1), zoom_point(2, y=0.1, zoom=1)]
        self.assertEqual(covered_focus(zoomed_film(shown, points=high), self.root), [f"scene 1: {note}"])
        window = {"start": 1, "end": 5, "layout": {"name": "window", "slots": [clip]}}
        self.assertEqual(covered_focus(zoomed_film(window, points=high), self.root), [])
        self.assertEqual(covered_focus(film_spec(scenes=[shown]), self.root), [])

    def test_followed_subject_under_an_app_is_named(self) -> None:
        self.source = Source(Path("a.mp4"), (1920, 1080), 10, shape=16 / 9)
        shown = {"start": 1, "end": 5, "clip": {"file": SCREEN, "fit": "follow"}}
        spec = followed_film(shown, points=[{"time": 0, "x": 0.5, "y": 0.5}, {"time": 2, "x": 0.5, "y": 0.05}])
        note = (
            "scene 1: at 3 s the subject is at y 96, under the interface of the app. Show the clip in a layout, for "
            "example window"
        )
        self.assertEqual(covered_focus(spec, self.root), [note])

    def test_nothing_is_measured_without_ffprobe(self) -> None:
        self.which.return_value = None
        self.assertEqual(self.notes([0.5, 0.9]), [])
