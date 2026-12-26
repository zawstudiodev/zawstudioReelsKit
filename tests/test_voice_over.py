import importlib.util
import json
import tempfile
import unittest
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from unittest import mock

from reelskit.project import voice_over
from reelskit.project.assets import load_manifest, save_manifest, verify
from reelskit.project.script import Script, ScriptScene, Slot
from reelskit.project.voice_over import Overrun, Recorder, Take
from reelskit.sound import voice
from reelskit.sound.voice_model import Line, Speech
from reelskit.sound.words import SpokenWord
from support import touch

HAS_NUMPY = importlib.util.find_spec("numpy") is not None
RATE = 1000


def take(name: str, length: float, words: Sequence[SpokenWord] = ()) -> Take:
    return Take(name, f"assets/voice/{name}.wav", "", length, words=tuple(words))


def script(*texts: str, voice: str = "") -> Script:
    scenes = tuple(ScriptScene(f"s{number}", text) for number, text in enumerate(texts, start=1))
    return Script("en", scenes, voice=voice)


class PlaceTests(unittest.TestCase):
    def test_voices_start_with_their_scenes_and_never_speak_at_once(self) -> None:
        takes = [take("a", 2), take("b", 3), take("c", 1)]
        slots = [Slot(0.5, 3), Slot(3, 4), Slot(4, 8)]
        placed = voice_over.placed(takes, slots)
        self.assertEqual([item.start for item in placed], [0.5, 3, 6])
        self.assertEqual(voice_over.late(placed, slots), [("c", 2)])

    def test_open_times_follow_each_other_with_a_short_pause(self) -> None:
        placed = voice_over.placed([take("a", 2), take("b", 1), take("c", 1)], [Slot(), Slot(), Slot(9)])
        self.assertEqual([item.start for item in placed], [0, 2.3, 9])
        self.assertEqual(voice_over.late(placed, [Slot(), Slot(), Slot(9)]), [])

    def test_scene_without_an_end_lasts_until_the_next_one(self) -> None:
        takes = voice_over.placed([take("a", 1), take("b", 1), take("c", 1)], slots := [Slot(0), Slot(2, 5), Slot(7)])
        self.assertEqual(voice_over.rooms(takes, slots, 9), [2, 3, 2])
        self.assertEqual(voice_over.rooms(takes, slots, None), [2, 3, None])

    def test_open_scenes_are_limited_only_by_the_end_of_the_film(self) -> None:
        takes = voice_over.placed([take("a", 1), take("b", 1)], slots := [Slot(), Slot()])
        self.assertEqual(voice_over.rooms(takes, slots, 9), [None, 7.7])


class OverrunTests(unittest.TestCase):
    def test_voice_that_is_too_long_comes_with_two_ways_out(self) -> None:
        spoken, slots = script("one two three four five six seven eight nine ten", "short"), [Slot(1, 4), Slot(5, 7)]
        takes = voice_over.placed([take("s1", 4.02), take("s2", 1)], slots)
        self.assertEqual(voice_over.overruns(takes, slots, spoken, 7), [Overrun("s1", 4.02, 3, 10, 3, 5.1)])

    def test_voice_that_just_fits_is_fine(self) -> None:
        slots = [Slot(1, 4)]
        takes = voice_over.placed([take("s1", 3)], slots)
        self.assertEqual(voice_over.overruns(takes, slots, script("one two"), 7), [])
        self.assertEqual(voice_over.overruns(takes, [Slot()], script("one two"), None), [])


class CaptionTests(unittest.TestCase):
    def test_words_move_to_the_time_of_their_scene(self) -> None:
        takes = [
            replace(take("a", 1, [SpokenWord("One", 0.1, 0.5)]), start=0.5),
            replace(take("b", 2, [SpokenWord("Two", 0, 0.4), SpokenWord("three.", 0.4, 0.9)]), start=2),
        ]
        first, second = voice_over.captions(takes, 4)
        self.assertEqual((first.text, first.start), ("One", 0.6))
        self.assertLessEqual(first.end, 2)
        self.assertEqual(
            [(word.text, word.start, word.end) for word in second.words], [("Two", 2, 2.4), ("three.", 2.4, 2.9)]
        )

    def test_scenes_without_word_times_have_no_captions(self) -> None:
        self.assertEqual(voice_over.captions([take("a", 1)], 4), [])


def speak(line: Line) -> Speech:
    """Stand in for a model: every word lasts a tenth of a second, and its sound is louder the longer the text is."""
    words = line.text.split()
    times = [SpokenWord(word, index / 10, (index + 1) / 10) for index, word in enumerate(words)]
    return Speech([len(line.text) / 100] * (len(words) * RATE // 10), RATE, times)


@unittest.skipUnless(HAS_NUMPY, "needs numpy")
class RecorderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.project = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.project / "data").mkdir()
        self.speaker = mock.Mock(side_effect=speak)
        self.load = self.enterContext(mock.patch.object(voice, "speaker", return_value=self.speaker))

    def record(self, spoken: Script, slots: Sequence[Slot] = ()) -> list[Take]:
        recorder = Recorder(self.project, spoken)
        takes = [recorder.take(scene) for scene in spoken.scenes]
        placed = voice_over.placed(takes, slots or [Slot()] * len(takes))
        voice_over.save(self.project, spoken, placed)
        return placed

    def spoken_texts(self) -> list[str]:
        texts = [call.args[0].text for call in self.speaker.call_args_list]
        self.speaker.reset_mock()
        return texts

    def test_only_changed_scenes_are_spoken_again(self) -> None:
        first = self.record(script("One two", "Three"))
        self.assertEqual(self.spoken_texts(), ["One two", "Three"])
        self.assertEqual(self.record(script("One two", "Three")), first)
        self.load.assert_called_once()
        self.record(script("One  two", "Four"))
        self.assertEqual(self.spoken_texts(), ["Four"])
        self.record(script("One two", "Four", voice="am_puck"))
        self.assertEqual(self.spoken_texts(), ["One two", "Four"])
        (self.project / "assets/voice/s1.wav").unlink()
        self.record(script("One two", "Four", voice="am_puck"))
        self.assertEqual(self.spoken_texts(), ["One two"])

    def test_track_holds_every_voice_at_its_time(self) -> None:
        self.record(script("One two", "Three"), [Slot(0.1), Slot(0.5)])
        samples, rate = voice.read_wav(voice_over.track_of(self.project))
        self.assertEqual((rate, len(samples)), (RATE, 600))
        for at, level in ((0.05, 0), (0.15, 0.07), (0.25, 0.07), (0.4, 0), (0.55, 0.05)):
            with self.subTest(at):
                self.assertAlmostEqual(float(samples[round(at * RATE)]), level, places=3)

    def test_times_of_the_words_are_saved(self) -> None:
        takes = self.record(script("One two", "Three"), [Slot(0.1), Slot(0.5)])
        self.assertEqual(voice_over.load(self.project), takes)
        content = json.loads(voice_over.path_of(self.project).read_text(encoding="utf-8"))
        self.assertEqual(content["track"], "assets/voice/voice-over.wav")
        self.assertEqual(content["scenes"][0]["words"][1], {"text": "two", "start": 0.1, "end": 0.2})

    def test_sound_is_marked_as_made_by_ai(self) -> None:
        self.record(script("One two"))
        folder = self.project / voice_over.FOLDER
        self.assertEqual(verify(folder, load_manifest(folder)), [])
        records = {record.id: record for record in load_manifest(folder)}
        self.assertEqual(records.keys(), {"voice-over", "voice-over-s1"})
        for record in records.values():
            self.assertEqual(record.license, voice_over.LICENSE)
            self.assertEqual(
                record.extra,
                {"origin": "ai-generated", "tool": "reels voice", "model": "Kokoro-82M", "voice": "af_heart"},
            )
        self.assertEqual(records["voice-over-s1"].tags, ("voice", "s1"))

    def test_own_words_in_the_manifest_stay(self) -> None:
        self.record(script("One two"))
        folder = self.project / voice_over.FOLDER
        first, *rest = load_manifest(folder)
        save_manifest(folder, [replace(first, tags=("calm",), extra=first.extra | {"note": "ask Ola"}), *rest])
        self.record(script("One two three", voice="am_puck"))
        found = next(record for record in load_manifest(folder) if record.id == first.id)
        self.assertEqual(found.tags, ("calm",))
        self.assertEqual((found.extra["note"], found.extra["voice"]), ("ask Ola", "am_puck"))
        self.assertEqual(verify(folder, load_manifest(folder)), [])

    def test_stopped_run_keeps_the_scenes_that_are_ready(self) -> None:
        self.speaker.side_effect = [speak(Line("One two", "en", "kokoro", "af_heart")), KeyboardInterrupt]
        with self.assertRaises(KeyboardInterrupt):
            self.record(script("One two", "Three"))
        self.speaker.reset_mock()
        self.speaker.side_effect = speak
        voice_over.require_own_files(self.project, script("One two", "Three"))
        self.record(script("One two", "Three"))
        self.assertEqual(self.spoken_texts(), ["Three"])

    def test_recording_of_a_person_is_never_replaced(self) -> None:
        for name in ("s1", "voice-over"):
            path = touch(self.project / "assets/voice" / f"{name}.wav", b"my own voice")
            with self.subTest(name), self.assertRaisesRegex(FileExistsError, "is not a file from reels voice"):
                voice_over.require_own_files(self.project, script("One"))
            path.unlink()
        self.record(script("One"))
        voice_over.require_own_files(self.project, script("One"))
        touch(self.project / "assets/voice/s1.wav", b"edited in another program")
        with self.assertRaises(FileExistsError):
            voice_over.require_own_files(self.project, script("One"))

    def test_words_are_heard_when_the_model_gives_no_times(self) -> None:
        self.speaker.side_effect = lambda line: replace(speak(line), words=None)
        spoken, listen = script("One"), mock.Mock(return_value=[SpokenWord("One", 0, 0.1)])
        found = Recorder(self.project, spoken).take(spoken.scenes[0], listen)
        listen.assert_called_once_with(self.project / "assets/voice/s1.wav", spoken.line(spoken.scenes[0]))
        self.assertEqual(found.words, (SpokenWord("One", 0, 0.1),))
        self.assertEqual(Recorder(self.project, spoken).take(spoken.scenes[0]).words, ())


if __name__ == "__main__":
    unittest.main()
