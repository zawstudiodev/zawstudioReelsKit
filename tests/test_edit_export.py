import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelskit.delivery.profiles import PLATFORMS, QUALITIES, SIZES
from reelskit.delivery.settings import Settings
from reelskit.motion import render as motion_render
from reelskit.motion.spec import MotionSpec
from reelskit.project import edit_export
from reelskit.project.edit_export import film_shots, markers, motion_shots, save_motion, split
from support import film_spec, scene, touch


def clip(start: float, end: float) -> dict[str, object]:
    return {"start": start, "end": end, "clip": {"file": "a.mp4"}}


class FilmShotTests(unittest.TestCase):
    def shots(self, *scenes: dict[str, object]) -> list[tuple[str, int, int]]:
        found = film_shots(film_spec(duration_s=10, scenes=list(scenes)))
        return [(shot.name, shot.span.first, shot.span.last) for shot in found]

    def test_text_does_not_cut_the_picture_behind_it(self) -> None:
        self.assertEqual(self.shots(scene(start=1, end=3)), [("background", 0, 300)])

    def test_background_fills_the_time_around_the_clips(self) -> None:
        expected = [("background", 0, 60), ("scene 1", 60, 120), ("background", 120, 300)]
        self.assertEqual(self.shots(clip(2, 4)), expected)

    def test_topmost_clip_gives_the_name(self) -> None:
        expected = [("scene 1", 0, 60), ("scene 2", 60, 150), ("scene 1", 150, 300)]
        self.assertEqual(self.shots(clip(0, 10), clip(2, 5)), expected)


class MotionShotTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name) / "reel"
        self.film = self.project / "out/reel.mp4"
        self.spec = MotionSpec(page="reel/film/index.html", duration=4, fps=30)

    def shots(self) -> tuple[list[tuple[str, int]], str]:
        shots, reason = motion_shots(self.spec, self.project, self.film)
        self.assertEqual(shots[-1].span.last, 120)
        return [(shot.name, shot.span.first) for shot in shots], reason

    def test_parts_of_the_sequence_are_the_shots(self) -> None:
        parts = {"parts": [["hook", 1], ["price", 1, {"gap": 0.5}], ["end", 9]]}
        touch(self.project / "data/timeline.json", json.dumps(parts).encode())
        self.assertEqual(self.shots(), ([("hook", 0), ("price", 45), ("end", 75)], "at the parts of timeline.json"))

    def test_finished_film_shows_the_scene_changes(self) -> None:
        touch(self.project / "film/index.html")
        touch(self.film)
        with mock.patch.object(edit_export, "found_changes", return_value=[1.5]):
            self.assertEqual(self.shots(), ([("shot 1", 0), ("shot 2", 45)], "at the scene changes of reel.mp4"))

    def test_film_without_known_changes_stays_whole(self) -> None:
        self.assertEqual(self.shots(), ([("film", 0)], ""))

    def test_only_a_page_without_a_background_gives_transparent_shots(self) -> None:
        touch(self.project / "data/timeline.json", b'{"parts": [["title", 1], ["scene", 3]]}')
        settings = Settings(30, SIZES["720p"], QUALITIES["draft"], PLATFORMS["all"], "", "")
        engine = mock.patch.multiple(motion_render, render=mock.DEFAULT, survey=mock.DEFAULT)
        with engine as fakes:
            fakes["survey"].return_value = [True, False]
            export = save_motion(self.spec, self.project, self.film, self.project, settings, workers=2)
        files = [clip.file for clip in export.tracks[0].clips]
        self.assertEqual(files, ["shot-01.mov", "shot-02.mp4"])
        self.assertEqual([call.args[2].name for call in fakes["render"].call_args_list], files)
        self.assertEqual([track.name for track in export.tracks], ["Picture"])
        self.assertIn("so its shots are transparent", export.notes[-1])


class SplitTests(unittest.TestCase):
    def test_time_before_the_first_name_is_the_opening(self) -> None:
        shots = split({30: "price", 200: "late"}, 90, 30)
        self.assertEqual(
            [(shot.name, shot.span.first, shot.span.last) for shot in shots], [("opening", 0, 30), ("price", 30, 90)]
        )


class MarkerTests(unittest.TestCase):
    def test_bars_after_the_film_are_left_out(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            touch(Path(folder) / "data/beats.json", b'{"bars": [0.5, 2.5, 4.5]}')
            found = markers([("scene 1", 0)], Path(folder), 120, 30)
        self.assertEqual(
            [(marker.name, marker.frame) for marker in found], [("scene 1", 0), ("bar 1", 15), ("bar 2", 75)]
        )
