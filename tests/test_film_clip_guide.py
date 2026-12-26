import unittest
from collections.abc import Mapping, Sequence
from typing import Any

from reelskit.film.clip_guide import arrivals, covered_points, guide_problems, unsearched_parts
from reelskit.film.spec import FilmSpec
from support import SCREEN, film_spec, followed_film, scene, zoom_point, zoomed_film

ZOOMED = {"file": SCREEN, "fit": "zoom"}
FOLLOWED = {"file": SCREEN, "fit": "follow", "from_s": 2}
SHAPE = 16 / 9


def film(
    *points: dict[str, float], clip: dict[str, Any] | None = None, **marks: Sequence[Mapping[str, float]]
) -> FilmSpec:
    return zoomed_film({"start": 1, "end": 5, "clip": {**ZOOMED, **(clip or {})}}, file=SCREEN, points=points, **marks)


def way(*places: tuple[float, float], **entry: Sequence[object]) -> FilmSpec:
    """Return a film that follows a subject from second 2 of a video on. Each place has its time and its height."""
    points = [{"time": time, "x": 0.5, "y": y} for time, y in places]
    return followed_film({"start": 1, "end": 5, "clip": FOLLOWED}, file=SCREEN, points=points, **entry)


class ProblemTests(unittest.TestCase):
    def problems(self, spec: FilmSpec, duration: float = 9) -> list[str]:
        return guide_problems(spec.scenes[0].clips[0], duration)

    def test_clip_without_points_says_how_to_get_them(self) -> None:
        spec = zoomed_film({"start": 1, "end": 5, "clip": ZOOMED}, file="other.mp4", points=[zoom_point(1)])
        advice = "write them by hand or take them from a click log: reels zoom <project>"
        self.assertEqual(self.problems(spec), [f"no points for {SCREEN} in data/zoom.json, {advice}"])
        self.assertEqual(
            self.problems(zoomed_film({"start": 1, "end": 5, "clip": {"file": SCREEN}}, points=[zoom_point(1)])), []
        )

    def test_ring_and_cursor_need_their_marks(self) -> None:
        look = {"ring_color": "#FFFFFF", "cursor_scale": 2}
        self.assertEqual(
            self.problems(film(zoom_point(1), clip=look)),
            [
                f"ring_color: {SCREEN} has no clicks in data/zoom.json",
                f"cursor_scale: {SCREEN} has no cursor in data/zoom.json",
            ],
        )
        marks = [{"time": 1, "x": 0, "y": 1}]
        self.assertEqual(self.problems(film(clip=look, clicks=marks, cursor=marks)), [])

    def test_first_point_after_the_end_of_the_video_is_named(self) -> None:
        spec = film(*map(zoom_point, (1, 4, 7, 8)))
        self.assertEqual(
            self.problems(spec, 4),
            [f"point 3 of {SCREEN} in data/zoom.json is at 7 s, after the end of the video at 4.00 s"],
        )
        self.assertEqual(
            self.problems(way((1, 0.5), (4.2, 0.5)), 4),
            [f"point 2 of {SCREEN} in data/reframe.json is at 4.2 s, after the end of the video at 4.00 s"],
        )

    def test_clip_without_a_path_says_how_to_get_it(self) -> None:
        advice = "write them by hand or let a face detector find them: reels reframe <project>"
        spec = film_spec(scenes=[{"start": 1, "end": 5, "clip": FOLLOWED}])
        self.assertEqual(self.problems(spec), [f"no points for {SCREEN} in data/reframe.json, {advice}"])
        self.assertEqual(self.problems(way((1, 0.5))), [])


class ArrivalTests(unittest.TestCase):
    def test_only_the_points_of_the_scene_have_a_frame(self) -> None:
        spec = film(*map(zoom_point, (1, 2, 3.5, 5.99, 6)), clip={"from_s": 2})
        found = [(frame, point.time) for frame, point in arrivals(spec.scenes[0], 0, 30)]
        self.assertEqual(found, [(30, 2), (75, 3.5)])
        self.assertEqual(
            list(arrivals(film_spec(scenes=[{"start": 1, "end": 5, "clip": ZOOMED}]).scenes[0], 0, 30)), []
        )
        self.assertEqual(list(arrivals(way((2, 0.5)).scenes[0], 0, 30)), [])


class CoveredTests(unittest.TestCase):
    def covered(self, spec: FilmSpec, slot: int = 0) -> list[tuple[float, int]]:
        return covered_points(spec.scenes[0], slot, spec.fps, SHAPE, spec.size[1])

    def test_point_that_the_camera_cannot_bring_to_the_middle_is_named(self) -> None:
        points = (zoom_point(1, y=0.1, zoom=1), zoom_point(2), zoom_point(3, y=0.95, zoom=1.5))
        self.assertEqual(self.covered(film(*points)), [(2, 192), (4, 1776)])
        self.assertEqual(self.covered(film(zoom_point(1, y=0.1, zoom=3))), [])

    def test_window_of_that_moment_counts(self) -> None:
        slots = [ZOOMED, {"file": "face.mp4"}]
        change = {"start": 3, "name": "picture-in-picture", "move_s": 0}
        layout = {"name": "top-bottom", "slots": slots, "changes": [change]}
        points = [zoom_point(1, y=0.02, zoom=1), zoom_point(2.5, x=0.4, y=0.02, zoom=1)]
        spec = zoomed_film({"start": 1, "end": 5, "layout": layout}, points=points)
        self.assertEqual((self.covered(spec), self.covered(spec, slot=1)), ([(3.5, 38)], []))

    def test_subject_counts_from_the_first_frame_of_the_scene(self) -> None:
        self.assertEqual(self.covered(way((0, 0.4), (1, 0.1), (3, 0.5), (3.5, 0.05), (9, 0.95))), [(1, 192), (2.5, 96)])
        self.assertEqual(self.covered(way((2.5, 0.1))), [(1.5, 192)])
        self.assertEqual(self.covered(way((3, 0.2), (4, 0.6))), [])


class SearchedTests(unittest.TestCase):
    def test_clip_that_shows_more_than_was_searched_is_named(self) -> None:
        note = (
            f"reels reframe did not look at all of {SCREEN} from 2 to 6 s, so the crop can miss the subject. Run it "
            "again with --replace, or add points by hand and delete searched"
        )
        self.assertEqual(unsearched_parts(way((1, 0.5), searched=[[0, 5]])), [f"scene 1: {note}"])
        one_frame_early = way((1, 0.5), searched=[[0, 5.97]])
        for spec in (one_frame_early, way((1, 0.5)), film(zoom_point(1)), film_spec()):
            self.assertEqual(unsearched_parts(spec), [])
        layout = {"name": "top-bottom", "slots": [{"file": "a.mp4"}, FOLLOWED]}
        points = [{"time": 1, "x": 0.5, "y": 0.5}]
        two = followed_film(scene(end=2), {"start": 2, "end": 6, "layout": layout}, points=points, searched=[[0, 1]])
        self.assertEqual(unsearched_parts(two), [f"scene 2, slot 2: {note}"])
