import contextlib
import io
import json
import tempfile
import unittest
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.cli.app import main
from reelskit.film.clips import Source
from reelskit.project.people import Face, Look
from support import scene, touch

PROJECT = Path("work/projects/reel")
PATHS = PROJECT / "data" / "reframe.json"
WALK, TALK = "work/assets/video/Spacer żółwia.mp4", "talk.mp4"
FOLLOWED = {"file": WALK, "fit": "follow"}
LEFT, RIGHT = Face(0.2, 0.4, 0.2), Face(0.8, 0.5, 0.2)


class ReframeCommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.output = self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.errors = self.enterContext(contextlib.redirect_stderr(io.StringIO()))
        self.which = self.enterContext(mock.patch("shutil.which", side_effect=lambda name: name))
        self.finder = self.enterContext(mock.patch("reelskit.cli.reframe.face_finder"))
        self.enterContext(mock.patch("reelskit.cli.reframe.read_source", side_effect=self.source))
        self.enterContext(mock.patch("reelskit.project.subject_search.look", side_effect=self.look))
        self.faces: Mapping[str, Sequence[Face]] = {WALK: [LEFT], TALK: [LEFT, RIGHT]}
        self.film(FOLLOWED)

    def source(self, file: Path) -> Source:
        return Source(file, (1920, 1080), 9, shape=16 / 9)

    def look(self, source: Source, start: float, end: float, find: object) -> tuple[list[Look], list[float]]:
        faces = next(faces for name, faces in self.faces.items() if source.file.name == Path(name).name)
        return [Look(start + index / 10, tuple(faces)) for index in range(round((end - start) * 10))], []

    def film(self, *clips: dict[str, Any]) -> None:
        data = {"duration_s": 6, "size": [1080, 1920], "background": "#000000", "font": "main.ttf"}
        data["scenes"] = [scene(end=6, clip=clip) for clip in clips]
        touch(PROJECT / "data" / "film.json", json.dumps(data).encode())

    def run_command(self, *options: str) -> int:
        return main(["reframe", str(PROJECT), *options])

    def saved(self) -> dict[str, list[dict[str, float]]]:
        return {clip["file"]: clip["points"] for clip in json.loads(PATHS.read_text(encoding="utf-8"))["clips"]}

    def assert_refused(self, message: str, *options: str) -> None:
        self.assertEqual(self.run_command(*options), 2)
        self.assertIn(f"[FAIL] {message}", self.errors.getvalue())

    def test_face_gives_the_path_of_the_crop(self) -> None:
        self.assertEqual(self.run_command("--model", "faces.onnx"), 0)
        self.finder.assert_called_once_with(Path("faces.onnx"))
        self.assertEqual(self.saved(), {WALK: [{"time": 0, "x": 0.2, "y": 0.4}]})
        self.assertIn(f"[OK] 1 point for the crop saved in {PATHS}", self.output.getvalue())

    def test_two_people_wait_for_a_choice(self) -> None:
        self.film({"file": TALK, "fit": "follow"})
        self.assertEqual(self.run_command(), 1)
        self.assertIn(f"[WARN] {TALK} shows several people at the same time, choose one with", self.errors.getvalue())
        self.assertRegex(
            self.output.getvalue(), r"talk\.mp4 +0\.0 +6\.5 +1 +0\.2 +0\.4 +0\.2\s+talk\.mp4 +0\.0 +6\.5 +2 +0\.8"
        )
        self.assertFalse(PATHS.exists())
        self.assertEqual(self.run_command("--person", "2"), 0)
        self.assertEqual(self.saved(), {TALK: [{"time": 0, "x": 0.8, "y": 0.5}]})

    def test_clip_that_is_ready_is_saved_when_another_one_waits(self) -> None:
        self.film(FOLLOWED, {"file": TALK, "fit": "follow"})
        self.assert_refused(f"--person belongs to one clip, name it with --clip: {WALK}, {TALK}", "--person", "1")
        self.assertEqual(self.run_command("--json"), 1)
        report = json.loads(self.output.getvalue())
        self.assertEqual([message["code"] for message in report["messages"]], ["reframe.choose", "reframe.saved"])
        self.assertEqual([(row["person"], row["x"]) for row in report["data"]["people"]], [(1, 0.2), (2, 0.8)])
        self.assertEqual([entry["file"] for entry in report["data"]["reframe"]], [WALK])
        self.assertEqual(self.run_command("--clip", f"./{TALK}", "--person", "1"), 0)
        self.assertEqual(list(self.saved()), [WALK, TALK])

    def test_clip_without_a_face_needs_points_by_hand(self) -> None:
        self.faces = {WALK: []}
        self.assertEqual(self.run_command(), 1)
        self.assertIn(f"[WARN] no face in {WALK}, write the points of its subject by hand", self.errors.getvalue())
        self.assertFalse(PATHS.exists())

    def test_part_without_the_face_is_named(self) -> None:
        def look(*arguments: Any) -> tuple[list[Look], list[float]]:
            return [Look(index / 10, (LEFT,) if index < 30 else ()) for index in range(65)], []

        self.enterContext(mock.patch("reelskit.project.subject_search.look", side_effect=look))
        self.assertEqual(self.run_command(), 0)
        self.assertIn(f"[WARN] no face to follow in {WALK} from 2.9 to 6.5 s, check", self.errors.getvalue())

    def test_corrected_path_is_replaced_only_on_request(self) -> None:
        touch(PATHS, json.dumps({"clips": [{"file": WALK, "points": [{"time": 0, "x": 0.9, "y": 0.9}]}]}).encode())
        before = PATHS.read_bytes()
        self.assert_refused(f"{PATHS} already has points for {WALK}. Add --replace to make new ones")
        self.finder.assert_not_called()
        self.assertEqual(PATHS.read_bytes(), before)
        self.assertEqual(self.run_command("--replace"), 0)
        self.assertEqual(self.saved()[WALK][0]["x"], 0.2)

    def test_damaged_file_stays_for_its_author(self) -> None:
        for content in (b'{"clips": [', b'{"clips": [{"file": "a.mp4", "points": 3}]}'):
            touch(PATHS, content)
            self.assert_refused("reframe.json", "--replace")
            self.assertEqual(PATHS.read_bytes(), content)
        self.finder.assert_not_called()

    def test_wrong_input_is_explained(self) -> None:
        self.assert_refused(f"{WALK} never shows several people at the same time, leave --person out", "--person", "1")
        self.assert_refused(f"no clip c.mp4 with the fit follow, use one of: {WALK}", "--clip", "c.mp4")
        self.film({"file": WALK})
        self.assert_refused(f'no clip in {PROJECT / "data" / "film.json"} has the fit follow, write "fit": "follow"')
        self.which.side_effect = lambda name: None if name == "ffmpeg" else name
        self.assert_refused("ffmpeg not found in PATH, the search for faces needs them")
        self.assertFalse(PATHS.exists())
