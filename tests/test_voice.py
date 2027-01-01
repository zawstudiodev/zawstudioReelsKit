import math
import random
import shutil
import struct
import tempfile
import unittest
import wave
from pathlib import Path

from reelskit.sound import voice
from reelskit.standards import VOICE_CLEAN_FLOOR_DB

RATE = 48000


def recording(path: Path, noise: float) -> Path:
    """Write a hum like a voice with a pause in every two seconds, over white noise."""
    source, samples = random.Random(1), []
    for index in range(RATE * 6):
        time = index / RATE
        value = source.gauss(0, noise)
        if time % 2 < 1.2:
            value += sum(math.sin(2 * math.pi * 130 * k * time) / k for k in range(1, 15)) * 0.1
        samples.append(max(-32767, min(32767, int(value * 32767))))
    with wave.open(str(path), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    return path


class ChainTests(unittest.TestCase):
    def test_clean_recording_gets_no_noise_reduction(self) -> None:
        chain = ",".join(voice.filters(voice.Levels(VOICE_CLEAN_FLOOR_DB - 10, -20), "normal"))
        self.assertNotIn("afftdn", chain)
        self.assertIn("deesser", chain)

    def test_model_takes_the_place_of_the_built_in_reduction(self) -> None:
        chain = ",".join(voice.filters(voice.Levels(-40, -20), "normal", "voice.rnnn"))
        self.assertIn("arnndn=m=voice.rnnn", chain)
        self.assertNotIn("afftdn", chain)

    def test_model_name_that_could_change_the_filters_is_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, "rename the model"):
            voice.clean(Path("a.wav"), Path("b.wav"), "normal", Path("a,volume=9.rnnn"))


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class CleanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_noise_in_pauses_drops_and_the_voice_keeps_its_level(self) -> None:
        source = recording(self.folder / "noisy.wav", 0.01)
        content = source.read_bytes()
        before, after = voice.clean(source, self.folder / "out.wav", "normal")
        self.assertGreaterEqual(before.noise - after.noise, 10)
        self.assertAlmostEqual(after.voice, before.voice, delta=1)
        self.assertEqual(source.read_bytes(), content)

    def test_clean_recording_changes_little(self) -> None:
        source = recording(self.folder / "clean.wav", 0.0001)
        before, after = voice.clean(source, self.folder / "out.wav", "normal")
        self.assertAlmostEqual(after.voice, before.voice, delta=1)
        self.assertAlmostEqual(after.noise, before.noise, delta=3)

    def test_the_cleaned_sound_is_not_late(self) -> None:
        source, click = self.folder / "click.wav", RATE
        samples = [0] * (RATE * 2)
        samples[click] = 16000
        with wave.open(str(source), "wb") as file:
            file.setnchannels(1)
            file.setsampwidth(2)
            file.setframerate(RATE)
            file.writeframes(struct.pack(f"<{len(samples)}h", *samples))
        voice.clean(source, self.folder / "out.wav", "normal")
        with wave.open(str(self.folder / "out.wav"), "rb") as file:
            written = struct.unpack(f"<{file.getnframes()}h", file.readframes(file.getnframes()))
        self.assertAlmostEqual(max(range(len(written)), key=lambda index: abs(written[index])), click, delta=2)


if __name__ == "__main__":
    unittest.main()
