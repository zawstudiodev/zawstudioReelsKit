import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

from reelskit.film.clips import Source
from reelskit.project import face_search
from reelskit.project.face_search import MODEL, MODEL_PAGE, face_finder, look
from reelskit.project.people import Face, Look
from support import touch

SOURCE = Source(Path("walk.mp4"), (1920, 1080), 20, shape=16 / 9)
SIZE = 640 * 360 * 3


class FfmpegStandIn:
    """Gives the pictures of a video and writes the cuts of the filter ``scdet``, as ffmpeg does."""

    def __init__(self, pictures: bytes, cuts: str = "") -> None:
        self.stdout, self.cuts = io.BytesIO(pictures), cuts
        self.command: list[str] = []
        self.killed = False

    def __call__(self, command: list[str], *, cwd: Path, **options: object) -> FfmpegStandIn:
        self.command = command
        if self.cuts:
            touch(cwd / "cuts.txt", self.cuts.encode())
        return self

    def __enter__(self) -> FfmpegStandIn:
        return self

    def __exit__(self, *error: object) -> None:
        self.stdout.close()

    def kill(self) -> None:
        self.killed = True


def brightness(picture: bytes, size: tuple[int, int]) -> tuple[Face, ...]:
    return (Face(picture[0] / 10, 0.5, 0.2),)


class LookTests(unittest.TestCase):
    def look(self, start: float, end: float, ffmpeg: FfmpegStandIn) -> tuple[list[Look], list[float]]:
        with mock.patch.object(subprocess, "Popen", ffmpeg):
            return look(SOURCE, start, end, brightness)

    def test_pictures_get_the_times_of_the_video(self) -> None:
        ffmpeg = FfmpegStandIn(b"".join(bytes([value]) * SIZE for value in (1, 2, 3)))
        looks, cuts = self.look(4.5, 4.75, ffmpeg)
        self.assertEqual([(seen.time, seen.faces[0].x) for seen in looks], [(4.5, 0.1), (4.6, 0.2), (4.7, 0.3)])
        self.assertEqual(cuts, [])
        self.assertEqual(ffmpeg.command[ffmpeg.command.index("-frames:v") + 1], "3")
        self.assertIn("scale=640:360", ffmpeg.command[ffmpeg.command.index("-vf") + 1])

    def test_cut_never_starts_before_its_picture(self) -> None:
        lines = "frame:3    pts:1000000 pts_time:1\nlavfi.scd.time=1\nframe:9    pts:2366667 pts_time:2.366667\n"
        ffmpeg = FfmpegStandIn(bytes(SIZE), lines + "lavfi.scd.time=2.366667\n")
        self.assertEqual(self.look(2, 6, ffmpeg)[1], [3, 4.367])

    def test_video_without_a_picture_is_named(self) -> None:
        with self.assertRaisesRegex(ValueError, r"^cannot read walk\.mp4 from 1 to 2\.5 s, it is damaged, not fully"):
            self.look(1, 2.5, FfmpegStandIn(b""))

    def test_stopped_search_stops_ffmpeg(self) -> None:
        ffmpeg = FfmpegStandIn(bytes(SIZE))
        with mock.patch.object(subprocess, "Popen", ffmpeg), self.assertRaises(KeyboardInterrupt):
            look(SOURCE, 0, 1, mock.Mock(side_effect=KeyboardInterrupt))
        self.assertTrue(ffmpeg.killed)

    def test_small_pictures_keep_the_shape_of_the_video(self) -> None:
        for shape, size in ((16 / 9, (640, 360)), (9 / 16, (360, 640)), (1, (640, 640)), (1000, (640, 2))):
            self.assertEqual(face_search._small_size(shape), size)


class DamagedModelError(Exception):
    """Stands in for ``cv2.error``."""


class FinderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))

    def opencv(self, **create: Any) -> None:
        silent = SimpleNamespace(setLogLevel=lambda level: None, LOG_LEVEL_ERROR=2)
        module = SimpleNamespace(
            error=DamagedModelError,
            utils=SimpleNamespace(logging=silent),
            FaceDetectorYN=SimpleNamespace(create=mock.Mock(**create)),
        )
        self.enterContext(mock.patch.dict(sys.modules, {"cv2": module}))

    def test_missing_package_says_how_to_install_it(self) -> None:
        self.enterContext(mock.patch.dict(sys.modules, {"cv2": None}))
        with self.assertRaisesRegex(RuntimeError, r"^missing package: opencv-python\. Run: .*\[faces\]"):
            face_finder(MODEL)

    @unittest.skipIf(find_spec("numpy") is None, "needs numpy")
    def test_missing_model_says_where_it_comes_from(self) -> None:
        self.opencv()
        page = MODEL_PAGE.replace(".", r"\.")
        for model, place in ((MODEL, " and save it as .*yunet_2026may.onnx$"), (Path("own.onnx"), "$")):
            with self.subTest(model), self.assertRaisesRegex(FileNotFoundError, f"^no such model: .*{page}{place}"):
                face_finder(model)

    @unittest.skipIf(find_spec("numpy") is None, "needs numpy")
    def test_other_model_is_refused(self) -> None:
        self.opencv(side_effect=DamagedModelError)
        touch(Path("own.onnx"))
        with self.assertRaisesRegex(ValueError, r"^not a model for faces: own\.onnx, download "):
            face_finder(Path("own.onnx"))

    @unittest.skipIf(find_spec("numpy") is None, "needs numpy")
    def test_boxes_become_shares_of_the_picture(self) -> None:
        import numpy as np

        touch(Path("own.onnx"))
        rows = np.array([[10, 5, 20, 10, 0.9], [-30, 45, 20, 20, 0.9]], np.float32)
        detector = mock.Mock()
        detector.detect.side_effect = [(1, rows), (1, None)]
        self.opencv(return_value=detector)
        find = face_finder(Path("own.onnx"))
        self.assertEqual(find(bytes(80 * 50 * 3), (80, 50)), (Face(0.25, 0.2, 0.2), Face(0, 1, 0.4)))
        detector.setInputSize.assert_called_once_with((80, 50))
        self.assertEqual(find(bytes(80 * 50 * 3), (80, 50)), ())


if __name__ == "__main__":
    unittest.main()
