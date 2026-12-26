import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.cli import voice as command
from reelskit.cli.app import main
from reelskit.project.captions import load
from reelskit.sound import voice, voice_model
from reelskit.sound.voice_model import MODELS, Line, Speech
from reelskit.sound.words import SpokenWord
from support import FONT, scene, touch

HAS_NUMPY = importlib.util.find_spec("numpy") is not None
PROJECT = Path("work/projects/film ż")
RATE = 1000
FILM: dict[str, Any] = {
    "duration_s": 6,
    "size": [1080, 1920],
    "background": "#000000",
    "font": FONT,
    "scenes": [scene(start=0, end=2), scene(start=2, end=6)],
}
HOOK = {"name": "hook", "text": "Three mistakes in every reel.", "scene": 1}
OFFER = {"name": "offer", "text": "Write to us today.", "scene": 2}


def speak(line: Line) -> Speech:
    """Stand in for a model that needs a fifth of a second for a word."""
    words = [SpokenWord(word, index / 5, (index + 1) / 5) for index, word in enumerate(line.text.split())]
    return Speech([0.1] * (len(words) * RATE // 5), RATE, words if MODELS[line.model].has_words else None)


class VoiceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.speaker = self.enterContext(mock.patch.object(voice, "speaker", return_value=speak))
        self.enterContext(mock.patch.object(voice_model, "missing_packages", return_value=[]))
        self.files = self.enterContext(mock.patch.object(voice_model, "missing_files", return_value=[]))
        self.download = self.enterContext(mock.patch.object(voice_model, "download"))
        self.captions = PROJECT / "data" / "captions.json"
        self.write("film", FILM)
        self.script(HOOK, OFFER)

    def write(self, name: str, content: object) -> None:
        touch(PROJECT / "data" / f"{name}.json", json.dumps(content).encode())

    def script(self, *scenes: dict[str, Any], **fields: Any) -> None:
        self.write("script", {"language": "en", "scenes": scenes} | fields)

    def run_voice(self, *options: str, code: int = 0) -> dict[str, Any]:
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["voice", str(PROJECT), *options, "--json"]), code, output.getvalue())
        answer: dict[str, Any] = json.loads(output.getvalue())
        self.assertEqual([item for item in answer["messages"] if item["code"] == "other"], [])
        return answer

    def texts(self, answer: dict[str, Any], level: str) -> list[str]:
        return [message["text"] for message in answer["messages"] if message["level"] == level]


class RefusalTests(VoiceTest):
    """What stops the command before the voice says a word."""

    def test_list_shows_every_model(self) -> None:
        output = self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.assertEqual(main(["voice", "--list", "--json"]), 0)
        models = json.loads(output.getvalue())["data"]["models"]
        self.assertEqual([model["name"] for model in models], list(MODELS))
        self.assertEqual(models[0]["license"], "Apache-2.0")
        self.assertIn("pl", models[1]["voices"])
        self.assertEqual(main(["voice", "--list"]), 0)
        self.assertIn("af_heart, af_alloy", output.getvalue())

    def test_project_and_script_are_needed(self) -> None:
        for arguments, problem in (
            ([], "name the project folder with data/script.json, or add --list to see the voices"),
            (["none"], "no such project: none"),
        ):
            errors = self.enterContext(contextlib.redirect_stderr(io.StringIO()))
            self.assertEqual(main(["voice", *arguments]), 2)
            self.assertIn(problem, errors.getvalue())
        (PROJECT / "data" / "script.json").unlink()
        self.assertRegex(
            self.texts(self.run_voice(code=2), "fail")[0], r"script\.json, write there what the voice says"
        )

    def test_wrong_script_is_refused_before_the_model_is_loaded(self) -> None:
        self.script(HOOK | {"scene": 3})
        problem = "script.json: hook: scene must be from 1 to 2, as in film.json, not 3"
        self.assertEqual(self.texts(self.run_voice(code=2), "fail"), [problem])
        self.speaker.assert_not_called()

    def test_model_is_downloaded_only_after_a_yes(self) -> None:
        self.files.return_value = MODELS["kokoro"].files
        answer = self.run_voice(code=2)
        self.assertEqual(answer["messages"][-1]["code"], "argument.no_answer")
        output = self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        with mock.patch("reelskit.cli.console.confirmed", return_value=False) as asked:
            self.assertEqual(main(["voice", str(PROJECT)]), 1)
        self.assertIn("Nothing was downloaded. Answer y or add --yes", output.getvalue())
        self.assertRegex(asked.call_args.args[0], r"Download 354 MB from .+ Your script stays on this computer\.$")
        self.download.assert_not_called()
        self.speaker.assert_not_called()

    def test_missing_package_comes_with_its_extra(self) -> None:
        with mock.patch.object(voice_model, "missing_packages", return_value=["kokoro-onnx"]):
            answer = self.run_voice(code=2)
        self.assertRegex(self.texts(answer, "fail")[0], r"^missing packages: kokoro-onnx\. Run: .+\[voice\]")
        self.speaker.assert_not_called()

    def test_own_recording_is_not_replaced(self) -> None:
        own = touch(PROJECT / "assets/voice/hook.wav", b"my own voice")
        self.assertEqual(self.run_voice(code=2)["messages"][0]["code"], "voice.other_file")
        self.assertEqual(own.read_bytes(), b"my own voice")
        self.speaker.assert_not_called()

    def test_captions_without_a_way_to_find_the_words_stop_first(self) -> None:
        self.script({"name": "a", "text": "Dzień dobry"}, model="chatterbox", language="pl")
        with mock.patch("reelskit.sound.speech_model.missing_packages", return_value=["faster-whisper"]):
            answer = self.run_voice("--captions", code=2)
        self.assertRegex(
            self.texts(answer, "fail")[0], r"^missing packages: faster-whisper\. chatterbox has no word times"
        )
        self.speaker.assert_not_called()


@unittest.skipUnless(HAS_NUMPY, "needs numpy")
class VoiceCommandTests(VoiceTest):
    def test_script_becomes_a_voice_for_every_scene_and_for_the_film(self) -> None:
        answer = self.run_voice()
        names = ("hook.wav", "offer.wav", "voice-over.wav")
        for name in names:
            self.assertTrue((PROJECT / "assets/voice" / name).is_file(), name)
        first, second = answer["data"]["scenes"]
        self.assertEqual((first["name"], first["start"], first["length"], first["scene_length"]), ("hook", 0, 1, 2))
        self.assertEqual((second["start"], second["words"][0]["text"]), (2, "Write"))
        self.assertEqual(answer["files"], [str(PROJECT / "assets/voice/voice-over.wav")])
        self.assertEqual(self.texts(answer, "warn"), [])
        track = (PROJECT / "assets/voice/voice-over.wav").as_posix()
        self.assertIn(f'add to film.json: "voice": {{"file": "{track}"}}', self.texts(answer, "note")[-1])
        self.write("film", FILM | {"voice": {"file": track}})
        self.assertNotIn("does not play the voice yet", str(self.run_voice()["messages"]))

    def test_missing_model_is_downloaded_with_yes(self) -> None:
        self.files.return_value = MODELS["kokoro"].files
        answer = self.run_voice("--yes")
        self.assertEqual(
            [call.args[1].name for call in self.download.call_args_list], ["kokoro-v1.0.onnx", "voices-v1.0.bin"]
        )
        self.assertEqual(answer["messages"][0]["text"], "kokoro-v1.0.onnx of the voice model kokoro downloaded")

    def test_saved_voice_needs_no_model(self) -> None:
        self.run_voice()
        self.files.return_value = MODELS["kokoro"].files
        texts = self.texts(self.run_voice(), "ok")
        self.assertEqual(texts[0], "the voice of hook has not changed: 1 s")
        self.speaker.assert_called_once()

    def test_long_voice_comes_with_two_ways_out(self) -> None:
        self.script(HOOK | {"text": "one " * 14}, OFFER)
        self.assertEqual(
            self.texts(self.run_voice(), "warn"),
            [
                "the voice of hook takes 2.8 s and its scene 2 s: take out about 4 of 14 words, "
                "or let the scene end at 2.8 s",
                "the voice of offer starts 0.8 s late, because the voice before it still speaks",
            ],
        )

    def test_captions_have_the_words_of_the_script(self) -> None:
        self.write("captions", {"captions": [{"start": 0, "end": 1, "text": "Old"}]})
        self.run_voice("--captions")
        items = load(self.captions)
        self.assertEqual(" ".join(item.text for item in items), f"{HOOK['text']} {OFFER['text']}")
        self.assertEqual([word.start for word in items[-1].words][-1], 2.6)
        self.assertEqual(load(self.captions.with_name("captions.backup-1.json"))[0].text, "Old")

    def test_captions_after_the_end_of_the_film_are_an_error(self) -> None:
        self.script(HOOK, OFFER | {"text": "word " * 25})
        answer = self.run_voice("--captions", code=1)
        self.assertEqual(answer["messages"][-1]["code"], "captions.after_film")
        self.assertTrue(self.captions.is_file())

    def test_model_without_word_times_is_heard(self) -> None:
        self.script({"name": "a", "text": "Dzień dobry \N{EN DASH} 5 zł."}, model="chatterbox", language="pl")
        heard = [
            SpokenWord("Dzień", 0, 0.3),
            SpokenWord("dobry", 0.3, 0.6),
            SpokenWord("5", 0.7, 0.8),
            SpokenWord("zł", 0.8, 1),
        ]
        with (
            mock.patch("reelskit.sound.speech_model.missing_packages", return_value=[]),
            mock.patch("reelskit.cli.speech.prepare", return_value=True),
            mock.patch.object(command, "find_words", return_value=heard) as find,
        ):
            answer = self.run_voice()
        find.assert_called_once_with(PROJECT / "assets/voice/a.wav", "small", "pl")
        words = [word["text"] for word in answer["data"]["scenes"][0]["words"]]
        self.assertEqual(words, ["Dzień", "dobry \N{EN DASH}", "5", "zł."])

    def test_missing_word_times_are_only_a_warning(self) -> None:
        self.script({"name": "a", "text": "Dzień dobry"}, model="chatterbox", language="pl")
        with mock.patch("reelskit.sound.speech_model.missing_packages", return_value=["faster-whisper"]):
            answer = self.run_voice()
        warning = "chatterbox does not tell when it says a word, so voice.json has no word times"
        self.assertEqual(self.texts(answer, "warn"), [warning])

    def test_animated_film_gets_the_voice_in_its_score(self) -> None:
        (PROJECT / "data" / "film.json").unlink()
        score = touch(PROJECT / "film" / "score.py", b"def compose(): ...")
        self.write("motion", {"page": "page.html", "duration": 6, "score": score.as_posix()})
        self.script({"name": "a", "text": "One"})
        self.assertIn("with for_score() in its score", self.texts(self.run_voice(), "note")[-1])
        touch(score, b'VOICE = Path(__file__).parents[1] / "assets/voice/voice-over.wav"')
        self.assertNotIn("for_score", str(self.run_voice()["messages"]))


if __name__ == "__main__":
    unittest.main()
