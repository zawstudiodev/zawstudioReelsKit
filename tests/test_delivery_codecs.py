import json
import tempfile
import unittest
import unittest.mock
from dataclasses import replace
from pathlib import Path

from reelskit.delivery import encoding
from reelskit.delivery.platform_limits import codec_conflicts
from reelskit.delivery.profiles import PLATFORMS, QUALITIES, SIZES
from reelskit.delivery.settings import Choice, problems, resolve


def arguments(codec: str, available: frozenset[str]) -> list[str]:
    quality = replace(QUALITIES["standard"], codec=codec)
    with (
        unittest.mock.patch.object(encoding, "_available", return_value=available),
        unittest.mock.patch.object(encoding, "require_ffmpeg"),
    ):
        return encoding.video_arguments(30, SIZES["1080p"], quality)


class EncoderArgumentsTest(unittest.TestCase):
    def test_hevc_has_the_apple_tag(self) -> None:
        found = arguments("hevc", frozenset({"libx265"}))
        self.assertIn("libx265", found)
        self.assertEqual(found[found.index("-tag:v") + 1], "hvc1")

    def test_av1_takes_the_encoder_that_is_there(self) -> None:
        self.assertIn("libsvtav1", arguments("av1", frozenset({"libsvtav1", "libaom-av1"})))
        self.assertIn("libaom-av1", arguments("av1", frozenset({"libaom-av1"})))

    def test_a_missing_encoder_is_named(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "libsvtav1 or libaom-av1"):
            arguments("av1", frozenset())


class PlatformCodecTest(unittest.TestCase):
    def test_every_platform_takes_h264(self) -> None:
        self.assertEqual([codec_conflicts(platform, "h264") for platform in PLATFORMS.values()], [[]] * len(PLATFORMS))

    def test_a_shared_profile_names_each_platform_without_the_format(self) -> None:
        found = codec_conflicts(PLATFORMS["all"], "av1")
        self.assertEqual([note.split()[0] for note in found], ["instagram", "tiktok", "youtube"])
        self.assertEqual(codec_conflicts(PLATFORMS["facebook"], "av1"), [])
        self.assertIn("nobody has checked", codec_conflicts(PLATFORMS["x"], "hevc")[0])


class ProjectCodecTest(unittest.TestCase):
    def test_reel_json_sets_the_codec_and_the_option_wins(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder) / "data"
            data.mkdir()
            (data / "reel.json").write_text(json.dumps({"codec": "hevc", "fps": 30, "resolution": "1080p"}), "utf-8")
            self.assertEqual(resolve(Path(folder), Choice()).quality.codec, "hevc")
            self.assertEqual(resolve(Path(folder), Choice(codec="av1")).quality.codec, "av1")
        self.assertTrue(problems({"codec": "vp9"}))


if __name__ == "__main__":
    unittest.main()
