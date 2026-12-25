import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.cli.app import main
from reelskit.film.clips import Source
from support import scene, touch

PROJECT = Path("work/projects/reel")
CLIP = "work/assets/video/Mój ekran.mp4"
ZOOMED = {"file": CLIP, "fit": "zoom"}
CLICKS = {"clicks": [{"time": 2, "x": 0.2, "y": 0.5}, {"time": 4, "x": 0.8, "y": 0.5}]}


class ZoomCommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.output = self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.errors = self.enterContext(contextlib.redirect_stderr(io.StringIO()))
        self.which = self.enterContext(mock.patch("shutil.which", return_value="ffprobe"))
        source = Source(Path(CLIP), (1920, 1080), 9, shape=16 / 9)
        self.enterContext(mock.patch("reelskit.cli.zoom.read_source", return_value=source))
        touch(Path(CLIP))
        self.film(ZOOMED)
        self.log(CLIP + ".cursor.json")

    def film(self, *clips: dict[str, Any]) -> None:
        data = {"duration_s": 6, "size": [1080, 1920], "background": "#000000", "font": "main.ttf"}
        data["scenes"] = [scene(end=6, clip=clip) for clip in clips]
        touch(PROJECT / "data" / "film.json", json.dumps(data).encode())

    def log(self, name: str, log: object = CLICKS) -> None:
        touch(Path(name), json.dumps(log).encode())

    def points(self) -> dict[str, list[float]]:
        saved = json.loads((PROJECT / "data" / "zoom.json").read_text(encoding="utf-8"))
        return {clip["file"]: [point["time"] for point in clip["points"]] for clip in saved["clips"]}

    def assert_refused(self, message: str, *options: str) -> None:
        self.assertEqual(main(["zoom", str(PROJECT), *options]), 2)
        self.assertIn(f"[FAIL] {message}", self.errors.getvalue())

    def test_log_next_to_the_recording_gives_its_points(self) -> None:
        self.assertEqual(main(["zoom", str(PROJECT)]), 0)
        self.assertEqual(self.points(), {CLIP: [1.7, 3.7]})
        self.assertIn(f"[OK] 2 points for the zoom saved in {PROJECT / 'data' / 'zoom.json'}", self.output.getvalue())
        self.assertRegex(self.output.getvalue(), r"Mój ekran\.mp4 +1\.70 +0\.200 +0\.500 +1\.2")

    def test_corrected_points_are_replaced_only_on_request(self) -> None:
        touch(PROJECT / "data" / "zoom.json", json.dumps({"clips": [{"file": CLIP} | CLICKS]}).encode())
        before = (PROJECT / "data" / "zoom.json").read_bytes()
        self.assert_refused(f"{PROJECT / 'data' / 'zoom.json'} already has points for {CLIP}. Add --replace to make")
        self.assertEqual((PROJECT / "data" / "zoom.json").read_bytes(), before)
        self.assertEqual(main(["zoom", str(PROJECT), "--replace", "--zoom", "3"]), 0)
        self.assertEqual(self.points(), {CLIP: [1.7, 3.7]})

    def test_damaged_file_stays_for_its_author(self) -> None:
        for content in (b'{"clips": [', b'{"clips": [{"file": "a.mp4", "points": 3}]}'):
            touch(PROJECT / "data" / "zoom.json", content)
            self.assert_refused("zoom.json", "--replace")
            self.assertEqual((PROJECT / "data" / "zoom.json").read_bytes(), content)

    def test_one_of_several_recordings_can_be_chosen(self) -> None:
        self.film(ZOOMED, ZOOMED | {"file": "b.mp4"}, {"file": "c.mp4"})
        self.log("clicks.json")
        self.assert_refused(f"no such click log: {Path('b.mp4.cursor.json')}, name it with --log <file>, or write the")
        self.assertFalse((PROJECT / "data" / "zoom.json").exists())
        self.assert_refused(
            f"--log belongs to one recording, name it with --clip: {CLIP}, b.mp4", "--log", "clicks.json"
        )
        self.assert_refused(f"no clip c.mp4 with the fit zoom, use one of: {CLIP}, b.mp4", "--clip", "c.mp4")
        self.assertEqual(main(["zoom", str(PROJECT), "--clip", "./b.mp4", "--log", "clicks.json"]), 0)
        self.assertEqual(list(self.points()), ["b.mp4"])
        self.log(CLIP + ".cursor.json", {"clicks": CLICKS["clicks"][:1]})
        self.assertEqual(main(["zoom", str(PROJECT), "--clip", CLIP]), 0)
        self.assertEqual(self.points(), {"b.mp4": [1.7, 3.7], CLIP: [1.7]})
        self.assertIn("[OK] 1 point for the zoom saved in ", self.output.getvalue())

    def test_log_without_clicks_leaves_the_points_to_the_author(self) -> None:
        self.log("way.json", {"cursor": [{"time": 1, "x": 0.5, "y": 0.5}]})
        self.assertEqual(main(["zoom", str(PROJECT), "--log", "way.json", "--json"]), 0)
        report = json.loads(self.output.getvalue())
        self.assertEqual([message["code"] for message in report["messages"]], ["zoom.no_clicks", "zoom.saved"])
        self.assertEqual(report["files"], [str(PROJECT / "data" / "zoom.json")])
        self.assertEqual(report["data"]["zoom"][0]["cursor"], [{"time": 1.0, "x": 0.5, "y": 0.5}])

    def test_wrong_input_is_explained(self) -> None:
        self.log("wrong.json", {"a": 1})
        for message, options in (
            ("no clicks in wrong.json, it must be a log of OpenScreen or Cap", ["--log", "wrong.json"]),
            ("no such click log: none.json", ["--log", "none.json"]),
            ("--zoom must be from 1 to 10, not 0.5", ["--zoom", "0.5"]),
            ("--zoom must be from 1 to 10, not 11", ["--zoom", "11"]),
        ):
            with self.subTest(message):
                self.assert_refused(message, *options)
        self.film({"file": CLIP})
        self.assert_refused(f'no clip in {PROJECT / "data" / "film.json"} has the fit zoom, write "fit": "zoom" next')
        (PROJECT / "data" / "film.json").rename(PROJECT / "data" / "motion.json")
        self.assert_refused("motion.json has no clips with the fit zoom, only a scene of film.json can have one")
        self.which.return_value = None
        self.assert_refused("ffprobe was not found in PATH, it reads the length of the recording")
        self.assertFalse((PROJECT / "data" / "zoom.json").exists())
