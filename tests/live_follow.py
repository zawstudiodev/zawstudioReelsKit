import hashlib
import importlib.util
import json
import unittest
import urllib.request
from pathlib import Path
from typing import Any

from live_support import LiveTestCase, raw_pictures, run
from reelskit.film.reframe import face_detector
from reelskit.standards import LAYOUT_SIZE, SAFE_MARGIN

SAMPLES = "https://raw.githubusercontent.com/intel-iot-devkit/sample-videos/57978890822836f2b4743852f04f62fc511757e4/"
WALKING = ("face-demographics-walking.mp4", "91af68da819a9c0caab06c6c21414e6ebdb378ff28fee90e1f937165bc1007c6", 54.5, 3)
CROWD = (
    "face-demographics-walking-and-pause.mp4",
    "d88ab9aa03634f66f8815db3dc940e1cdd80b098440effb20882e814fd206bf5",
    61,
    5,
)


@unittest.skipUnless(importlib.util.find_spec("cv2"), "the reframe extra is not installed")
class FollowFootageTests(LiveTestCase):
    """Real people, from the sample videos of Intel (CC BY 4.0). Nothing of them is committed to the kit."""

    def setUp(self) -> None:
        super().setUp()
        self.reels("init", "clips")
        self.project = self.root / "work/projects/clips"
        (self.project / "data/motion.json").unlink()

    def footage(self, sample: tuple[str, str, float, float]) -> str:
        name, digest, start, length = sample
        with urllib.request.urlopen(SAMPLES + name, timeout=120) as response:
            data = response.read()
        self.assertEqual(hashlib.sha256(data).hexdigest(), digest, name)
        download = self.root / "download" / name
        download.parent.mkdir(exist_ok=True)
        self.addCleanup(download.unlink, missing_ok=True)
        download.write_bytes(data)
        clip = self.write(f"work/assets/video/{name}", "")
        cut = ("ffmpeg", "-v", "error", "-y", "-ss", str(start), "-i", download, "-t", str(length))
        made = run(*cut, "-an", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", clip)
        self.assertEqual(made.returncode, 0, made.stderr)
        film: dict[str, Any] = {"duration_s": length, "fps": 30, "size": list(LAYOUT_SIZE), "font": self.font()}
        scene = {"start": 0, "end": length, "clip": {"file": clip.relative_to(self.root).as_posix()}}
        self.write("work/projects/clips/data/film.json", film | {"background": "#101018", "scenes": [scene]})
        return clip.relative_to(self.root).as_posix()

    def render(self) -> Path:
        self.reels("render", self.project, "--quality", "draft", "--size", "720p")
        return self.project / "out/clips.mp4"

    def test_the_face_of_a_walking_person_stays_in_the_safe_area_in_every_render(self) -> None:
        clip = self.footage(WALKING)
        self.reels("reframe", clip, "--project", self.project)
        saved = self.project / "data/reframe.json"
        path = json.loads(saved.read_text("utf-8"))["clips"][clip]
        across = [x for _, x, _ in path]
        self.assertGreater(max(across) - min(across), 150, path)
        found = saved.read_bytes()
        self.reels("reframe", clip, "--project", self.project, "--replace")
        self.assertEqual(saved.read_bytes(), found)
        film = self.render()
        first = film.read_bytes()
        self.assertEqual(self.render().read_bytes(), first)
        width, height = LAYOUT_SIZE[0] // 2, LAYOUT_SIZE[1] // 2
        margin = SAFE_MARGIN // 2
        detect = face_detector()
        pictures = raw_pictures(film, (width, height))[::5]
        faces = [detect(picture, width, height) for picture in pictures]
        self.assertGreaterEqual(sum(map(bool, faces)), len(pictures) * 0.8)
        for number, boxes in enumerate(faces):
            for x, y, w, h in boxes:
                with self.subTest(picture=number):
                    self.assertTrue(margin <= x and x + w <= width - margin, (x, w))
                    self.assertTrue(margin <= y and y + h <= height - margin, (y, h))

    def test_a_clip_with_more_than_one_person_asks_whom_to_follow(self) -> None:
        clip = self.footage(CROWD)
        output = self.reels("reframe", clip, "--project", self.project, code=2)
        self.assertIn("choose one with --person left or --person right", output)
        self.assertFalse((self.project / "data/reframe.json").exists())
        self.reels("reframe", clip, "--project", self.project, "--person", "left")
        self.assertTrue((self.project / "data/reframe.json").is_file())


if __name__ == "__main__":
    unittest.main()
