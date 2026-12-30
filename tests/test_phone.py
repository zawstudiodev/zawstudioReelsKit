import math
import shutil
import tempfile
import unittest
import unittest.mock as mock
from pathlib import Path

from reelskit.cli.app import main
from reelskit.cli.codes import identify
from reelskit.delivery.runner import run_ffmpeg
from reelskit.sound import phone
from reelskit.sound.phone import CANCELLED, LOW, RATE, Loss, find_losses
from reelskit.standards import MAX_MONO_LOSS_DB, MAX_PHONE_SPEAKER_LOSS_DB, PHONE_SPEAKER_CUT_HZ
from support import quiet


def tone(seconds: float, left: float = 0.5, right: float = 0.5, high_share: float = 1.0) -> list[float]:
    samples: list[float] = []
    for number in range(round(seconds * RATE)):
        value = math.sin(2 * math.pi * 1000 * number / RATE)
        samples += [left * value, right * value, left * value * high_share, right * value * high_share]
    return samples


class PhoneRulesTests(unittest.TestCase):
    def test_limits(self) -> None:
        self.assertEqual((PHONE_SPEAKER_CUT_HZ, MAX_PHONE_SPEAKER_LOSS_DB, MAX_MONO_LOSS_DB), (300, 10, 6))

    def test_sound_that_a_phone_keeps_has_no_loss(self) -> None:
        self.assertEqual(find_losses(tone(2)), [])
        self.assertEqual(find_losses(tone(2, right=0)), [])

    def test_inverted_channel_cancels(self) -> None:
        losses = find_losses(tone(2, right=-0.5))
        self.assertEqual([(loss.kind, loss.start, loss.end) for loss in losses], [(CANCELLED, 0, 2)])

    def test_only_low_tones_are_lost(self) -> None:
        losses = find_losses(tone(1) + tone(1, high_share=0.1))
        self.assertEqual(
            [(loss.kind, loss.start, loss.end, round(loss.decibels)) for loss in losses], [(LOW, 1, 2, 20)]
        )

    def test_silence_is_not_judged(self) -> None:
        self.assertEqual(find_losses(tone(2, 0.001, -0.001)), [])

    def test_command_fails_and_names_the_place(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "deep.wav"
            file.touch()
            with mock.patch.object(phone, "measure", return_value=[Loss(LOW, 1, 2, 24)]), quiet() as output:
                self.assertEqual(main(["phone", str(file)]), 1)
        message = output.getvalue().split("[WARN] ")[1].strip()
        self.assertIn("deep.wav at 0:01.000 to 0:02.000 (up to 24 dB)", message)
        self.assertEqual(identify(message)[0], "sound.phone_speaker")


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class PhoneFfmpegTests(unittest.TestCase):
    def test_real_files(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            cases = {"high": ("1000", ""), "low": ("60", ""), "flipped": ("1000", "pan=stereo|c0=c0|c1=-1*c0")}
            found = {}
            for name, (frequency, effect) in cases.items():
                file = Path(folder) / f"{name}.wav"
                extra = ("-af", effect) if effect else ("-ac", "2")
                run_ffmpeg("-f", "lavfi", "-i", f"sine=frequency={frequency}:duration=2", *extra, file)
                found[name] = [loss.kind for loss in phone.measure(file)]
        self.assertEqual(found, {"high": [], "low": [LOW], "flipped": [CANCELLED]})
