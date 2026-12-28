import unittest
import unittest.mock as mock

from reelskit.delivery import hardware
from reelskit.delivery.encoding import video_arguments, video_filter
from reelskit.delivery.profiles import QUALITIES, SIZES


class HardwareTests(unittest.TestCase):
    def choose(self, asked: str, quality: str, working: tuple[str, ...]) -> tuple[str, str]:
        with mock.patch.object(hardware, "works", lambda kind: kind in working):
            chosen, note = hardware.choose_encoder(asked, QUALITIES[quality])
        return chosen.encoder, note

    def test_auto_uses_a_card_only_for_a_draft(self) -> None:
        self.assertEqual(self.choose("auto", "draft", ("qsv",)), ("h264_qsv", ""))
        self.assertEqual(self.choose("auto", "standard", ("qsv",)), ("", ""))
        self.assertEqual(self.choose("auto", "draft", ()), ("", ""))
        self.assertEqual(self.choose("cpu", "draft", ("qsv",)), ("", ""))

    def test_auto_keeps_a_preview_on_the_processor(self) -> None:
        with mock.patch.object(hardware, "works", return_value=True):
            automatic, _ = hardware.choose_encoder("auto", QUALITIES["draft"], preview=True)
            named, _ = hardware.choose_encoder("nvenc", QUALITIES["draft"], preview=True)
        self.assertEqual((automatic.encoder, named.encoder), ("", "h264_nvenc"))

    def test_card_that_does_not_work_falls_back_with_a_note(self) -> None:
        encoder, note = self.choose("nvenc", "draft", ())
        self.assertEqual(encoder, "")
        self.assertIn("does not work", note)

    def test_colour_tags_come_from_the_same_filter(self) -> None:
        with mock.patch.object(hardware, "works", return_value=True):
            quality, _ = hardware.choose_encoder("nvenc", QUALITIES["draft"])
        arguments = video_arguments(30, SIZES["1080p"], quality)
        self.assertIn("h264_nvenc", arguments)
        self.assertNotIn("libx264", arguments)
        self.assertIn("color_trc=bt709", video_filter(1080, 1920))
