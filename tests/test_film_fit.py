import importlib.util
import tempfile
import unittest
import wave
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.film.fit import MAX_TRACK_S, fitted
from support import film_spec, scene

HAS_SOUND = all(importlib.util.find_spec(name) for name in ("numpy", "scipy"))

if HAS_SOUND:
    import numpy as np

    from reelskit.sound.synth import SR

ROOT = Path("project")
SONG: dict[str, Any] = {"file": "music/song.mp3", "start_s": 3, "volume": 0.5, "fade_out_s": 1}


def tone(seconds: float, volume: float = 0.5) -> Any:
    """Return one long note for both channels, as ffmpeg gives it: the samples of the channels take turns."""
    wave = volume * np.sin(np.arange(round(seconds * SR)) / 20)
    return np.repeat(wave, 2)


def length_of(file: str) -> float:
    with wave.open(file) as sound:
        return float(sound.getnframes() / sound.getframerate())


class PlainFilmTests(unittest.TestCase):
    def test_film_without_fit_stays_the_same_and_needs_no_package(self) -> None:
        with mock.patch("importlib.util.find_spec", return_value=None):
            for changes in ({}, {"audio": SONG}, {"tracks": [SONG | {"role": "music"}]}):
                spec = film_spec(**changes)
                with fitted(spec, ROOT) as (played, music):
                    self.assertIs(played, spec)
                    self.assertEqual(music, ())

    def test_missing_packages_are_named_with_the_command(self) -> None:
        with (
            mock.patch("importlib.util.find_spec", return_value=None),
            self.assertRaisesRegex(RuntimeError, "missing packages: numpy, scipy. Run: python -m pip install "),
            fitted(film_spec(audio=SONG | {"fit": "loop"}), ROOT),
        ):
            pass


@unittest.skipUnless(HAS_SOUND, "numpy and scipy are not installed")
class FittedTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.read = self.enterContext(mock.patch("reelskit.sound.beats.read_samples", return_value=tone(6)))

    def test_music_gets_a_file_as_long_as_the_film(self) -> None:
        song = SONG | {"fit": "loop"}
        with fitted(film_spec(voice={"file": "voice.wav"}, music=song), self.root) as (played, music):
            assert played.music is not None
            self.assertAlmostEqual(length_of(played.music.file), 15, places=3)
            self.assertEqual((played.music.start_s, played.music.volume, played.music.fade_out_s), (0, 0.5, 1))
            self.assertIsNone(played.music.fit)
            self.assertEqual(Path(played.music.file).name, "song.wav")
            self.assertEqual([(fit.name, fit.at, fit.audio.file) for fit in music], [("music", 0, SONG["file"])])
            assert played.voice is not None
            self.assertEqual(played.voice.file, "voice.wav")
        self.assertFalse(Path(played.music.file).exists())
        self.assertEqual(self.read.call_args.args[:2], ((self.root / SONG["file"]).resolve(), 3))

    def test_track_lasts_from_its_start_to_the_end_of_the_film(self) -> None:
        bell, song = {"file": "bell.wav", "role": "effect"}, SONG | {"role": "music", "fit": "loop"}
        scenes = [scene(), scene(start=4, end=9, name="menu")]
        tracks = [bell, song | {"at": 2.5}, song | {"scene": "menu", "at": 1}]
        with fitted(film_spec(scenes=scenes, tracks=tracks), self.root) as (played, music):
            self.assertEqual([fit.name for fit in music], ["track 2", "track 3"])
            self.assertEqual(played.tracks[0].file, "bell.wav")
            for track, at in zip(played.tracks[1:], (2.5, 5), strict=True):
                self.assertAlmostEqual(length_of(track.file), 15 - at, places=3)
            self.assertEqual([(track.at, track.scene) for track in played.tracks[1:]], [(2.5, None), (1, "menu")])

    def test_peaks_above_the_limit_of_the_file_are_not_cut_off(self) -> None:
        self.read.return_value = tone(6, volume=1.6)
        with (
            fitted(film_spec(audio=SONG | {"fit": "loop"}), self.root) as (played, _),
            wave.open(str(played.audio and played.audio.file)) as sound,
        ):
            samples = np.frombuffer(sound.readframes(SR), "<i2")
        at_the_top = np.abs(samples) > 0.999 * np.abs(samples).max()
        self.assertLess(at_the_top.mean(), 0.05)

    def test_only_an_ending_reads_the_whole_track(self) -> None:
        for fit, seconds in (("loop", 16), ("ending", MAX_TRACK_S + 1)):
            with fitted(film_spec(audio=SONG | {"fit": fit}), self.root):
                self.assertEqual(self.read.call_args.args[2:], (seconds, SR, 2))

    def test_track_that_cannot_be_fitted_is_named(self) -> None:
        end = f"cannot find the ending of song.mp3, it plays more than {MAX_TRACK_S} s: raise start_s or save a shorter"
        for sound, fit, problem in (
            (tone(0.5), "loop", "cannot make song.mp3 15 s long: it has only 0.50 s of sound"),
            (np.zeros(12 * SR), "ending", "cannot make song.mp3 15 s long: it is silent"),
            (np.zeros((MAX_TRACK_S + 1) * SR * 2), "ending", end),
        ):
            self.read.return_value = sound
            spec = film_spec(audio=SONG | {"fit": fit})
            with self.subTest(problem), self.assertRaisesRegex(ValueError, problem), fitted(spec, self.root):
                pass


if __name__ == "__main__":
    unittest.main()
