import json
import tempfile
import unittest
from pathlib import Path

from reelskit.cli.match import write_grade
from reelskit.film.clips import chains, save_luts
from reelskit.film.grade_match import matching, measure
from reelskit.film.look import Grade
from reelskit.motion.clips import Cut, Recording, cut_arguments
from support import film_spec
from test_film_clips import CLIP, part


class LutTest(unittest.TestCase):
    def test_film_lut_reaches_every_clip_without_its_own(self) -> None:
        spec = film_spec(
            lut="look.cube",
            scenes=[
                {"start": 0, "end": 2, "clip": {"file": CLIP}},
                {"start": 2, "end": 4, "clip": {"file": CLIP, "lut": "own.cube"}},
            ],
        )
        self.assertEqual([scene.clip.lut for scene in spec.scenes if scene.clip], ["look.cube", "own.cube"])
        self.assertIn("own.cube", spec.recordings)

    def test_lut_is_applied_to_the_clip_under_a_plain_name(self) -> None:
        graph = chains([part(lut="work/assets/luts/a.cube")], 0, (1080, 1920), 30)[0]
        self.assertIn("format=gbrp,lut3d=file=lut0.cube", graph)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "a.cube").write_text("LUT", encoding="utf-8")
            save_luts([part(lut="a.cube")], root, root)
            self.assertTrue((root / "lut0.cube").is_file())

    def test_other_files_are_refused(self) -> None:
        with self.assertRaises(ValueError):
            part(lut="look.png")

    def test_animated_film_cuts_the_clip_with_the_lut(self) -> None:
        cut = Cut("clip", Path("a.mp4"), 0, 1, 30, (0,), lut=Path("a.cube"))
        command = " ".join(
            cut_arguments(cut, Recording(1920, 1080, pixels=(1920, 1080)), (1920, 1080), range(1), Path())
        )
        self.assertIn("lut3d=file=look.cube", command)


class MatchTest(unittest.TestCase):
    def test_darker_bluish_clip_is_brought_to_the_target(self) -> None:
        source = measure(bytes((80, 90, 120, 60, 70, 90)))
        target = measure(bytes((120, 115, 110, 90, 85, 80)))
        grade = matching(source, target)
        self.assertGreater(grade.exposure, 1)
        self.assertGreater(grade.red, 1)
        self.assertLess(grade.blue, 1)

    def test_bright_skin_does_not_clip(self) -> None:
        skin = measure(bytes((240, 190, 160, 60, 45, 40)))
        grade = matching(skin, measure(bytes((255, 240, 230, 200, 190, 180))))
        self.assertLessEqual(grade.apply(240, 0), 255)
        self.assertLessEqual(240 * grade.gains()[0], 255.5)

    def test_grade_is_written_only_to_the_scenes_of_the_clip(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            film = root / "film.json"
            scenes = [{"clip": {"file": "a.mp4"}}, {"clip": {"file": "b.mp4"}}]
            film.write_text(json.dumps({"scenes": scenes}), encoding="utf-8")
            self.assertEqual(write_grade(film, root / "a.mp4", Grade(exposure=1.2), root), 1)
            saved = json.loads(film.read_text(encoding="utf-8"))["scenes"]
            self.assertEqual(saved[0]["clip"]["grade"]["exposure"], 1.2)
            self.assertNotIn("grade", saved[1]["clip"])
            with self.assertRaises(ValueError):
                write_grade(film, root / "c.mp4", Grade(), root)


if __name__ == "__main__":
    unittest.main()
