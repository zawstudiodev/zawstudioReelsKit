import importlib.util
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path

from reelskit.sound import midi


def track(*events: bytes) -> bytes:
    content = b"".join(events) + b"\x00\xff\x2f\x00"
    return b"MTrk" + len(content).to_bytes(4, "big") + content


def song(*tracks: bytes) -> bytes:
    return b"MThd\x00\x00\x00\x06\x00\x01" + len(tracks).to_bytes(2, "big") + b"\x00\x60" + b"".join(tracks)


def quarter(channel: int, pitch: int) -> bytes:
    return bytes((0, 0x90 | channel, pitch, 127, 0x60, pitch, 0))


TEMPO = track(b"\x00\xff\x51\x03\x07\xa1\x20", b"\x60\xff\x51\x03\x0f\x42\x40", b"\x82\x20\xff\x01\x00")


class MidiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def write(self, content: bytes) -> Path:
        path = self.folder / "tune.mid"
        path.write_bytes(content)
        return path

    def test_three_channels_and_a_tempo_change(self) -> None:
        notes = track(quarter(0, 60), quarter(1, 40), quarter(9, 36))
        found = midi.read(self.write(song(TEMPO, notes)))
        self.assertEqual(found.channels, (0, 1, 9))
        self.assertEqual(
            [(note.time, note.length, note.pitch) for note in found.notes],
            [(0.0, 0.5, 60), (0.5, 1.0, 40), (1.5, 1.0, 36)],
        )
        self.assertEqual(found.beats[:3], (0.0, 0.5, 1.5))
        self.assertEqual(found.bars, (0.0,))
        self.assertEqual(found.notes[0].strength, 1.0)

    def test_damaged_file_names_the_position(self) -> None:
        good = song(track(quarter(0, 60)))
        for content, problem in (
            (b"RIFF" + good, "not a MIDI file at byte 0"),
            (good[:-6], "ends too early at byte"),
            (song(track(b"\x00\x3c\x40")), "without an event at byte"),
        ):
            with self.subTest(problem), self.assertRaisesRegex(ValueError, problem):
                midi.read(self.write(content))

    @unittest.skipUnless(importlib.util.find_spec("scipy"), "needs the motion extra")
    def test_each_channel_plays_its_instrument(self) -> None:
        import numpy as np

        asked: list[int] = []

        def instrument(channel: int) -> Callable[[float, float], np.ndarray]:
            def made(pitch: float, seconds: float) -> np.ndarray:
                asked.append(channel)
                return np.ones(100) * 0.1

            return made

        found = midi.read(self.write(song(track(quarter(0, 60), quarter(1, 40), quarter(2, 50)))))
        midi.play(found, {channel: instrument(channel) for channel in range(3)})
        self.assertEqual(asked, [0, 1, 2])
        self.assertGreater(np.abs(midi.play(found)).max(), 0)


if __name__ == "__main__":
    unittest.main()
