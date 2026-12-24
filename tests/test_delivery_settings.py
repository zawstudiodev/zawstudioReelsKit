import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.delivery.encoding import video_arguments, video_filter
from reelskit.delivery.profiles import PLATFORMS, QUALITIES, SIZES
from reelskit.delivery.settings import Choice, Settings, resolve
from reelskit.film import ffmpeg, hyperframes
from reelskit.film.spec import FilmSpec
from reelskit.motion import render as motion
from reelskit.motion.spec import MotionSpec
from reelskit.project.scaffold import scaffold
from support import film_spec, touch


class ProjectCase(unittest.TestCase):
    def setUp(self) -> None:
        self.project = scaffold(Path(self.enterContext(tempfile.TemporaryDirectory())), "reel")

    def write(self, name: str, **values: Any) -> None:
        path = self.project / "data" / name
        current = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        path.write_text(json.dumps(current | values), encoding="utf-8")

    def resolve(self, **choice: Any) -> Settings:
        return resolve(self.project, Choice(**choice))


class ResolveTests(ProjectCase):
    def test_each_source_wins_over_the_next_one(self) -> None:
        self.write("reel.json", content="sport")
        self.assertEqual((self.resolve().fps, self.resolve().fps_source), (60, "recommended"))
        self.write("reel.json", fps=50)
        self.assertEqual((self.resolve().fps, self.resolve().fps_source), (50, "set in reel.json"))
        self.write("motion.json", fps=30)
        self.assertEqual((self.resolve().fps, self.resolve().fps_source), (30, "set in motion.json"))
        self.assertEqual((self.resolve(fps=60).fps, self.resolve(fps=60).fps_source), (60, "your choice"))

    def test_draft_is_small_unless_a_size_is_chosen(self) -> None:
        self.write("reel.json", resolution="4k")
        self.assertEqual(self.resolve().size.name, "4k")
        self.assertEqual(self.resolve(quality="draft").size.name, "720p")
        self.assertEqual(self.resolve(quality="draft", size="1080p").size.name, "1080p")

    def test_footage_is_not_read_when_everything_is_set(self) -> None:
        touch(self.project / "video" / "broken.mp4")
        self.assertEqual(self.resolve(fps=30, size="1080p").fps, 30)
        with self.assertRaises(RuntimeError):
            self.resolve()

    def test_unknown_values_are_refused(self) -> None:
        self.write("reel.json", platform="radio")
        with self.assertRaisesRegex(ValueError, "unknown platform 'radio'"):
            self.resolve()


class EncodingTests(unittest.TestCase):
    def test_keyframes_follow_the_frame_rate(self) -> None:
        arguments = " ".join(video_arguments(60, SIZES["1080p"], QUALITIES["standard"]))
        for part in ("-crf 16", "-maxrate 25M -bufsize 50M", "-g 120", "-r 60"):
            self.assertIn(part, arguments)

    def test_picture_is_converted_to_bt709_and_tagged(self) -> None:
        for scaling, flags in (("", ""), ("lanczos", ":flags=lanczos")):
            with self.subTest(scaling=scaling):
                self.assertEqual(
                    video_filter(720, 1280, scaling),
                    f"scale=720:1280:out_color_matrix=bt709:out_range=tv{flags},format=yuv420p,"
                    "setparams=range=tv:colorspace=bt709:color_primaries=bt709:color_trc=bt709",
                )

    def test_every_engine_uses_the_shared_conversion(self) -> None:
        size, quality, out = SIZES["720p"], QUALITIES["draft"], self.enterContext(tempfile.TemporaryDirectory())
        root, film = Path(out), FilmSpec.from_dict({"duration_s": 4, "composition": "film/index.html"})
        commands = {"ffmpeg": ffmpeg.build_command(film_spec(), root / "a.mp4", size, quality)}
        with (
            mock.patch.multiple(hyperframes, _capture=mock.DEFAULT, _require_length=mock.DEFAULT, _sound=lambda *_: []),
            mock.patch.object(hyperframes, "_run") as run,
        ):
            hyperframes.render(film, root, root / "b.mp4", size, quality)
        commands["hyperframes"] = run.call_args.args[0]
        with (
            mock.patch.multiple(motion, _require_tools=mock.DEFAULT, _capture=lambda *_: []),
            mock.patch.object(motion, "_run") as run,
        ):
            motion.render(
                MotionSpec(page="film/index.html", duration=2), root, root / "c.mp4", size=size, quality=quality
            )
        commands["motion"] = run.call_args.args[0]
        for engine, scaling in (("ffmpeg", ""), ("hyperframes", "lanczos"), ("motion", "")):
            with self.subTest(engine=engine):
                self.assertIn(video_filter(720, 1280, scaling), " ".join(commands[engine]))

    def test_sizes_over_the_platform_limits_are_reported(self) -> None:
        self.assertEqual(PLATFORMS["instagram"].conflicts(SIZES["1080p"]), [])
        self.assertEqual(len(PLATFORMS["instagram"].conflicts(SIZES["4k"])), 2)
        self.assertEqual(PLATFORMS["youtube"].conflicts(SIZES["4k"]), [])


if __name__ == "__main__":
    unittest.main()
