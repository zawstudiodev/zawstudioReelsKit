from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from reelskit.motion import audio_data


@unittest.skipUnless(importlib.util.find_spec("numpy"), "needs numpy")
class MeasureTests(unittest.TestCase):
    def sound(self) -> dict[str, object]:
        import numpy as np

        time = np.arange(audio_data.RATE) / audio_data.RATE
        tone = np.where(time < 0.5, np.sin(2 * np.pi * 80 * time), np.sin(2 * np.pi * 8000 * time))
        tone[: audio_data.RATE // 4] = 0
        return audio_data.measure(tone.astype(np.float32), 20, 20)

    def test_ranges_and_hits_follow_the_sound(self) -> None:
        found = self.sound()
        bass, high, hit = (found[name] for name in ("bass", "high", "hit"))
        assert isinstance(bass, list) and isinstance(high, list) and isinstance(hit, list)
        self.assertEqual(len(bass), 20)
        self.assertGreater(bass[8], 0.8)
        self.assertLess(high[8], 0.1)
        self.assertGreater(high[16], 0.8)
        self.assertIn(1.0, hit[4:7])
        self.assertEqual(bass[0], 0)

    def test_the_same_sound_gives_the_same_values_and_silence_gives_zeros(self) -> None:
        import numpy as np

        self.assertEqual(self.sound(), self.sound())
        silent = audio_data.measure(np.zeros(100, dtype=np.float32), 10, 5)
        self.assertEqual([silent[name] for name in ("level", "bass", "hit")], [[0.0] * 5] * 3)

    def test_values_are_saved_next_to_the_film(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            target = audio_data.save({"fps": 30, "level": [0.5]}, Path(folder) / "out")
            self.assertEqual(json.loads(target.read_text(encoding="utf-8"))["level"], [0.5])


if __name__ == "__main__":
    unittest.main()
