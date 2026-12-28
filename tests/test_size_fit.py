import subprocess
import tempfile
import unittest
import unittest.mock
from dataclasses import replace
from pathlib import Path
from shutil import which

from reelskit.delivery import encoding, size_fit
from reelskit.delivery.profiles import QUALITIES
from reelskit.delivery.size_fit import Film, advice, fit, parse_size, read_film


class SizeTextTests(unittest.TestCase):
    def test_sizes_are_read_with_decimal_units(self) -> None:
        self.assertEqual(parse_size("25MB"), 25_000_000)
        self.assertEqual(parse_size("800 kb"), 800_000)
        self.assertEqual(parse_size("1.5G"), 1_500_000_000)

    def test_other_texts_are_refused(self) -> None:
        for text in ("25", "MB", "0MB", "-1MB", "25MiB"):
            with self.subTest(text), self.assertRaises(ValueError):
                parse_size(text)


class AdviceTests(unittest.TestCase):
    FILM = Film(60.0, 1080, 1920, 30.0, 192_000)

    def test_a_generous_limit_needs_no_advice(self) -> None:
        self.assertEqual(advice(self.FILM, 100_000_000), "")

    def test_a_tight_limit_names_a_size_a_length_and_a_smaller_picture(self) -> None:
        note = advice(self.FILM, 12_000_000)
        self.assertIn("use --max-size 22MB", note)
        self.assertIn("make the film at most 34 s long", note)
        self.assertIn("--size 720p", note)


class FitCodecTests(unittest.TestCase):
    def encoded(self, codec: str, encoder: str) -> list[list[str]]:
        calls: list[list[str]] = []

        def ffmpeg(*arguments: str | Path) -> None:
            calls.append([str(argument) for argument in arguments])
            if calls[-1][-1] != "-":
                Path(calls[-1][-1]).write_bytes(b"x" * 950)

        film = Film(1.0, 360, 640, 30.0, None)
        with (
            tempfile.TemporaryDirectory() as folder,
            unittest.mock.patch.object(size_fit, "read_film", return_value=film),
            unittest.mock.patch.object(size_fit, "run_ffmpeg", ffmpeg),
            unittest.mock.patch.object(size_fit, "MIN_FIT_VIDEO_KBPS", 1),
            unittest.mock.patch.object(encoding, "_available", return_value=frozenset({encoder})),
            unittest.mock.patch.object(encoding, "require_ffmpeg"),
        ):
            file = Path(folder) / "film.mp4"
            file.write_bytes(b"x" * 2000)
            fit(file, 1000, replace(QUALITIES["draft"], codec=codec))
        return calls

    def test_a_fitted_film_keeps_its_codec(self) -> None:
        encoders = {"h264": "libx264", "hevc": "libx265", "av1": "libaom-av1"}
        for codec, encoder in encoders.items():
            with self.subTest(codec):
                calls = self.encoded(codec, encoder)
                self.assertEqual([call[call.index("-c:v") + 1] for call in calls], [encoder, encoder])
                self.assertEqual("hvc1" in calls[-1], codec == "hevc")

    def test_an_encoder_without_a_first_pass_runs_once(self) -> None:
        (call,) = self.encoded("av1", "libsvtav1")
        self.assertNotIn("-pass", call)


@unittest.skipUnless(which("ffmpeg") and which("ffprobe"), "ffmpeg is not installed")
class FitTests(unittest.TestCase):
    def film(self, folder: str, seconds: int) -> Path:
        file = Path(folder) / f"film-{seconds}.mp4"
        command = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=360x640:rate=30"]
        command += ["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-vf", "noise=alls=40:allf=t"]
        command += ["-t", str(seconds), "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", "-c:a", "aac"]
        subprocess.run([*command, str(file)], check=True)
        return file

    def test_films_of_three_lengths_fit_and_use_most_of_the_limit(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            for seconds in (2, 5, 9):
                with self.subTest(seconds=seconds):
                    file = self.film(folder, seconds)
                    limit = file.stat().st_size // 3
                    fit(file, limit, QUALITIES["draft"])
                    self.assertLessEqual(file.stat().st_size, limit)
                    self.assertGreaterEqual(file.stat().st_size, limit * 0.9)
                    self.assertAlmostEqual(read_film(file).duration, seconds, delta=0.1)
                    self.assertEqual(list(file.parent.glob(".reels-*")), [])

    def test_an_hevc_film_stays_hevc(self) -> None:
        if "libx265" not in encoding._available():
            self.skipTest("ffmpeg has no libx265")
        with tempfile.TemporaryDirectory() as folder:
            file = self.film(folder, 3)
            limit = file.stat().st_size // 3
            fit(file, limit, replace(QUALITIES["draft"], codec="hevc"))
            self.assertLessEqual(file.stat().st_size, limit)
            command = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries"]
            command += ["stream=codec_name,codec_tag_string", "-of", "csv=p=0", str(file)]
            found = subprocess.run(command, capture_output=True, text=True, check=True).stdout
            self.assertEqual(found.strip(), "hevc,hvc1")

    def test_a_small_film_is_not_touched(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            file = self.film(folder, 1)
            before = file.read_bytes()
            self.assertEqual(fit(file, len(before), QUALITIES["draft"]).video_bps, 0)
            self.assertEqual(file.read_bytes(), before)

    def test_an_impossible_limit_names_a_length_and_keeps_the_film(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            file = self.film(folder, 5)
            before = file.read_bytes()
            with self.assertRaisesRegex(ValueError, "it can last . s at most"):
                fit(file, 40_000, QUALITIES["draft"])
            self.assertEqual(file.read_bytes(), before)
