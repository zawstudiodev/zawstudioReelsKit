import json
import tempfile
import unittest
from pathlib import Path

from reelskit.film import screen_zoom, subject_path
from reelskit.film.guide_files import FOLLOW, ZOOM
from reelskit.film.screen_zoom import Mark, Point, Recording
from reelskit.film.subject_path import PathPoint, Subject
from reelskit.project.guided_clips import Use, path_of, save, uses
from support import SCREEN, film_spec


def recording(file: str, time: float) -> Recording:
    return Recording(file=file, points=(Point(time=time, x=0.5, y=0.5, zoom=2),), clicks=(Mark(time, 0.5, 0.5),))


class UseTests(unittest.TestCase):
    def test_every_place_of_a_clip_counts(self) -> None:
        zoomed, change = {"file": SCREEN, "fit": "zoom"}, {"start": 1, "name": "side-by-side"}
        slots = [{"file": "face.mp4"}, zoomed | {"file": f"./{SCREEN}", "from_s": 7}]
        layout = {"name": "top-bottom", "slots": slots, "changes": [change]}
        scenes = [{"start": 0, "end": 2, "clip": zoomed}, {"start": 0.5, "end": 2, "layout": layout}]
        spec = film_spec(scenes=[*scenes, {"start": 2, "end": 3, "text": "A", "size": 90, "y": 900}])
        found = uses(spec, ZOOM)
        self.assertEqual(list(found), [SCREEN])
        self.assertEqual(
            [[(window.x, window.y, window.w) for window in use.windows] for use in found[SCREEN]],
            [[(0, 0, 1080)], [(0, 776, 1080), (548, 288, 532)]],
        )
        self.assertEqual([(use.start, use.end) for use in found[SCREEN]], [(0, 2), (7, 8.5)])

    def test_only_clips_with_the_same_fit_are_found(self) -> None:
        clips = [{"file": "a.mp4", "fit": "zoom"}, {"file": "b.mp4", "fit": "follow"}, {"file": "c.mp4"}]
        spec = film_spec(scenes=[{"start": 0, "end": 2, "clip": clip} for clip in clips])
        self.assertEqual((list(uses(spec, ZOOM)), list(uses(spec, FOLLOW))), (["a.mp4"], ["b.mp4"]))
        self.assertIsInstance(uses(spec, FOLLOW)["b.mp4"][0], Use)
        self.assertEqual(uses(film_spec(), ZOOM), {})


class SaveTests(unittest.TestCase):
    def setUp(self) -> None:
        self.project = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = path_of(self.project, ZOOM)
        self.path.parent.mkdir()

    def test_points_of_other_clips_stay(self) -> None:
        first, second, third = recording("work/żółw.mp4", 1), recording(SCREEN, 2), recording(f"./{SCREEN}", 3)
        save(self.path, (), [first, second])
        save(self.path, screen_zoom.load(self.path).clips, [third])
        self.assertEqual(screen_zoom.load(self.path).clips, (first, third))
        self.assertEqual([file.name for file in self.path.parent.iterdir()], ["zoom.json"])

    def test_every_mark_has_a_line_of_its_own(self) -> None:
        save(self.path, (), [recording("żółw.mp4", 1)])
        text = self.path.read_text(encoding="utf-8")
        self.assertIn('\n        {"time": 1, "x": 0.5, "y": 0.5, "zoom": 2, "move_s": 0.8}\n', text)
        self.assertIn('"file": "żółw.mp4"', text)
        self.assertEqual(json.loads(text)["clips"][0]["cursor"], [])

    def test_path_names_only_its_cuts(self) -> None:
        path = path_of(self.project, FOLLOW)
        points = (PathPoint(time=1, x=0.5, y=0.4), PathPoint(time=3, x=0.2, y=0.4, cut=True))
        subject = Subject(file="walk.mp4", points=points, searched=((0, 4.5), (7, 9)))
        save(path, (), [subject])
        self.assertEqual(path.name, "reframe.json")
        self.assertEqual(subject_path.load(path).clips, (subject,))
        rows = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if "time" in line]
        self.assertEqual(rows, ['{"time": 1, "x": 0.5, "y": 0.4},', '{"time": 3, "x": 0.2, "y": 0.4, "cut": true}'])
