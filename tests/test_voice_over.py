import json
import socket
import tempfile
import unittest
import unittest.mock as mock
from pathlib import Path

from reelskit.cli.app import main
from reelskit.cli.codes import identify
from reelskit.project import assets, captions, voice_over
from reelskit.schema import SpecError
from reelskit.sound import tts
from reelskit.sound.words import SpokenWord
from support import quiet, touch

RATE = 8000


class FakeVoice:
    model = "Fake 1"

    def say(self, text: str) -> tts.Speech:
        return tts.Speech([0.5] * (RATE * len(text.split()) // 2), RATE)


class VoiceOverTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.project = Path(temporary.name)
        self.data = self.project / "data"
        self.data.mkdir()
        self.script([{"text": "One two. Three four.", "seconds": 4}, {"text": "A b c d e f g h.", "seconds": 2}])

    def script(self, scenes: list[dict[str, object]]) -> None:
        (self.data / "script.json").write_text(json.dumps({"scenes": scenes}), encoding="utf-8")

    def make(self, listen: voice_over.Listen | None = None, replace: bool = False) -> voice_over.Result:
        scenes = voice_over.load(self.data)[2]
        return voice_over.make(self.project, FakeVoice(), scenes, listen, replace)

    def test_one_file_per_scene_with_sentence_times_and_an_ai_mark(self) -> None:
        result = self.make()
        self.assertEqual([file.name for file in result.files], ["scene-01.wav", "scene-02.wav"])
        times = [(item.start, item.end, item.text) for item in captions.load(result.captions)]
        self.assertEqual(times[:2], [(0, 1, "One two."), (1.3, 2.3, "Three four.")])
        self.assertEqual(times[2][:2], (4, 8))
        records = assets.load_manifest(self.data / "voice")
        self.assertEqual({record.extra["origin"] for record in records}, {"ai-generated"})
        self.assertEqual(len(records), 2)

    def test_long_voice_is_reported(self) -> None:
        [note] = self.make().notes
        self.assertIn("scene 2: the voice takes 4.0 s and the scene 2 s", note)
        self.assertIn("at least 4.2 s", note)
        self.assertEqual(identify(note)[0], "voice.too_long")

    def test_word_times_only_when_the_words_match(self) -> None:
        self.script([{"text": "One two."}])
        heard = [SpokenWord("one", 0.1, 0.4), SpokenWord("two.", 0.5, 0.9)]
        [caption] = captions.load(self.make(lambda _: heard).captions)
        self.assertEqual([(word.text, word.start) for word in caption.words], [("One", 0.1), ("two.", 0.5)])
        result = self.make(lambda _: heard[:1], replace=True)
        self.assertIn("no word times", result.notes[0])
        self.assertFalse(captions.load(result.captions)[0].words)

    def test_old_files_stay_without_replace(self) -> None:
        self.make()
        with self.assertRaisesRegex(ValueError, "--replace"):
            self.make()

    def test_scene_without_text_is_refused(self) -> None:
        self.script([{"seconds": 2}])
        with self.assertRaises(SpecError):
            voice_over.load(self.data)

    def test_times_come_from_the_film(self) -> None:
        self.script([{"text": "Hi."}])
        (self.data / "film.json").write_text('{"scenes": [{"start": 2, "end": 5}]}', encoding="utf-8")
        [scene] = voice_over.load(self.data)[2]
        self.assertEqual((scene.start, scene.seconds), (2, 3))

    def test_command_runs_with_a_stand_in(self) -> None:
        with (
            mock.patch.dict(tts.PROVIDERS, {"kokoro": mock.Mock(return_value=FakeVoice())}),
            quiet() as output,
        ):
            code = main(["voice", str(self.project), "--voice-model", str(self.project)])
        self.assertEqual(code, 0)
        self.assertIn('"role": "voice"', output.getvalue())

    def test_command_opens_no_network_connection(self) -> None:
        refused = OSError("the script must not leave the computer")
        with (
            mock.patch.dict(tts.PROVIDERS, {"kokoro": mock.Mock(return_value=FakeVoice())}),
            mock.patch.object(socket.socket, "connect", side_effect=refused) as connect,
            mock.patch.object(socket.socket, "sendto", side_effect=refused) as send,
            mock.patch("socket.getaddrinfo", side_effect=refused) as resolve,
            quiet(),
        ):
            code = main(["voice", str(self.project), "--voice-model", str(self.project)])
        self.assertEqual(code, 0)
        self.assertEqual((connect.call_count, send.call_count, resolve.call_count), (0, 0, 0))


class KokoroTests(unittest.TestCase):
    def test_refuses_polish_and_missing_files(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "cannot read 'pl'"):
                tts.Kokoro(Path(folder), "pl")
            with self.assertRaisesRegex(FileNotFoundError, "kokoro-v1.0.onnx"):
                tts.Kokoro(Path(folder), "en-us")

    def test_loads_the_package_with_local_files(self) -> None:
        with tempfile.TemporaryDirectory() as folder, mock.patch("reelskit.sound.tts.sys") as system:
            system.version_info = (3, 14)
            for name in tts.KOKORO_FILES:
                touch(Path(folder) / name)
            module = mock.Mock()
            module.Kokoro.return_value.create.return_value = (mock.Mock(tolist=lambda: [0.0]), 24000)
            with mock.patch("reelskit.sound.tts.importlib.import_module", return_value=module):
                self.assertEqual(tts.Kokoro(Path(folder), "en-us").say("Hi"), ([0.0], 24000))
        self.assertEqual(module.Kokoro.return_value.create.call_args.kwargs, {"voice": "af_heart", "lang": "en-us"})


if __name__ == "__main__":
    unittest.main()
