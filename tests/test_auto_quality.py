from __future__ import annotations

import argparse
import contextlib
import io
import json
import shutil
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from reelskit.cli import app, auto_quality
from reelskit.delivery import auto_quality as search
from reelskit.delivery.encoding import video_arguments
from reelskit.delivery.profiles import QUALITIES, SIZES
from reelskit.delivery.settings import Settings
from reelskit.delivery.timing import Span
from reelskit.motion.spec import MotionSpec
from reelskit.standards import AUTO_BUFFER_S, AUTO_SHUTTER_SAMPLES


class SamplesTest(unittest.TestCase):
    def test_samples_are_spread_and_take_a_tenth_of_the_film(self) -> None:
        spans = search.sample_spans(30, 30)
        self.assertEqual([(span.first, span.last) for span in spans], [(135, 165), (435, 465), (735, 765)])
        self.assertEqual(len(search.sample_spans(180, 30)), 6)

    def test_a_film_shorter_than_a_sample_is_measured_whole(self) -> None:
        self.assertEqual([(span.first, span.last) for span in search.sample_spans(0.5, 30)], [(0, 15)])

    def test_the_log_gives_the_luma_of_every_frame(self) -> None:
        stats = "n:    1  XPSNR y: 41.5  XPSNR u: 50.1  XPSNR v: 50.0\nn:    2  XPSNR y: inf  XPSNR u: inf\n"
        self.assertEqual(search.frame_scores(stats), [41.5, 60])


class SearchTest(unittest.TestCase):
    def chosen(self, limit: int) -> tuple[search.Measured, int]:
        tried = []

        def measure(samples: object, fps: int, size: object, quality: object, folder: object) -> search.Measured:
            crf = quality.crf  # type: ignore[attr-defined]
            tried.append(crf)
            return search.Measured(crf, 45 if crf <= limit else 35, 30, 1)

        with unittest.mock.patch.object(search, "_measure", measure):
            found = search.search([], 30, SIZES["1080p"], "h264", Path())
        return found, len(tried)

    def test_the_highest_crf_that_reaches_the_target_is_found_in_few_tries(self) -> None:
        for limit, expected in ((28, 28), (20, 19), (12, 12)):
            with self.subTest(limit):
                found, tries = self.chosen(limit)
                self.assertEqual((found.crf, found.reached), (expected, True))
                self.assertLessEqual(tries, 3)

    def test_the_lowest_crf_is_taken_when_none_reaches_the_target(self) -> None:
        found, _ = self.chosen(5)
        self.assertEqual((found.crf, found.reached), (12, False))


class MeasureTest(unittest.TestCase):
    def test_candidates_are_encoded_with_a_small_rate_buffer(self) -> None:
        commands: list[list[str]] = []

        def ffmpeg(*arguments: object, folder: Path | None = None) -> bytes:
            commands.append([str(argument) for argument in arguments])
            if folder:
                (folder / "xpsnr.log").write_text("n:    1  XPSNR y: 41.0\n", encoding="utf-8")
            return b""

        size = SIZES["1080p"]
        with tempfile.TemporaryDirectory() as folder, unittest.mock.patch.object(search, "run_ffmpeg", ffmpeg):
            search.search([search.Sample(Path("sample.mp4"), 0)], 30, size, "h264", Path(folder))
        encode = commands[0]
        self.assertEqual(encode[encode.index("-bufsize") + 1], f"{size.peak_mbps * AUTO_BUFFER_S:g}M")
        whole = video_arguments(30, size, QUALITIES["standard"])
        self.assertEqual(whole[whole.index("-bufsize") + 1], f"{size.peak_mbps * 2}M")


class SampleRenderTest(unittest.TestCase):
    def test_samples_of_an_animated_film_are_drawn_without_motion_blur(self) -> None:
        args = argparse.Namespace(project_dir=Path("film"), ratio=None)
        settings = unittest.mock.Mock(spec=Settings, fps=30, size=SIZES["1080p"], ratio=None, platform=None)
        page = MotionSpec(page="index.html", duration=4)
        with (
            unittest.mock.patch("reelskit.motion.spec.load_spec", return_value=page),
            unittest.mock.patch.object(auto_quality, "loudness_target", return_value=None),
            unittest.mock.patch.object(auto_quality, "with_target", lambda spec, target: spec),
            unittest.mock.patch("reelskit.cli.params.given", return_value={}),
            unittest.mock.patch("reelskit.motion.render.render") as render,
            unittest.mock.patch("reelskit.motion.render.prepare_sound", return_value=(None, {})) as sound,
        ):
            _, _, draw = auto_quality._sample_renderer(args, Path("data/motion.json"), settings, Path("folder"))
            draw(Path("sample.mp4"), Span(0, 30, 30))
            draw(Path("other.mp4"), Span(60, 90, 30))
        self.assertEqual(render.call_args.args[0].samples, AUTO_SHUTTER_SAMPLES)
        self.assertEqual(render.call_args.kwargs["prepared"], (None, {}))
        sound.assert_called_once()


@unittest.skipUnless(shutil.which("ffmpeg") and search.measurable(), "needs ffmpeg with the xpsnr filter")
class RenderTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(contextlib.chdir(folder.name))
        data = Path("film") / "data"
        data.mkdir(parents=True)
        shutil.copy(Path(__file__).parents[1] / "examples/assets/fonts/ArchivoBlack-Regular.ttf", "font.ttf")
        scenes = [{"start": 0, "end": 3, "text": "Hello", "size": 90}]
        film = {"duration_s": 3, "size": [1080, 1920], "background": "#102030", "font": "font.ttf", "scenes": scenes}
        (data / "film.json").write_text(json.dumps(film), encoding="utf-8")

    def render(self, *options: str) -> tuple[int, str]:
        out = io.StringIO()
        args = ["render", "film", "--quality", "auto", "--size", "720p", "--fps", "30", "--skip-loudness"]
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = app.main([*args, *options])
        return code, out.getvalue()

    def test_the_film_is_rendered_with_the_measured_crf(self) -> None:
        code, out = self.render()
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"quality auto: CRF 28, XPSNR [\d.]+ dB, weakest frame [\d.]+ dB at [\d.]+ s")
        self.assertIn("% of the render time", out)
        self.assertTrue(Path("film/out/film.mp4").is_file())

    def test_without_the_filter_the_film_has_standard_quality(self) -> None:
        with unittest.mock.patch.object(search, "measurable", return_value=False):
            code, out = self.render()
        self.assertEqual(code, 0, out)
        self.assertIn("rendered with standard quality", out)
        self.assertNotIn("% of the render time", out)

    def test_a_preview_is_refused(self) -> None:
        code, out = self.render("--from", "1")
        self.assertNotEqual(code, 0)
        self.assertIn("chooses for the whole film", out)


if __name__ == "__main__":
    unittest.main()
