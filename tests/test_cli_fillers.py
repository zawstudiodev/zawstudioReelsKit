import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.cli.app import main
from reelskit.delivery import cut_sources
from reelskit.sound import speech_model
from reelskit.sound.words import SpokenWord
from support import touch
from test_cli_cut import fake_recording

PROJECT = Path("work/projects/film ż")
LIST = PROJECT / "data" / "cuts.json"
TALK = "video/talk.mp4"
WORDS = [
    SpokenWord(text, start, start + 0.4)
    for text, start in (("We", 0), ("open", 0.4), ("at", 0.8), ("We", 2), ("open", 2.4), ("um,", 3), ("at", 4))
]


class FillersCommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.enterContext(mock.patch.object(shutil, "which", return_value="ffmpeg"))
        self.enterContext(mock.patch.object(cut_sources, "read_recording", fake_recording))
        self.enterContext(mock.patch("reelskit.cli.fillers.read_recording", fake_recording))
        self.enterContext(mock.patch.object(speech_model, "to_download", return_value=None))
        self.listen = self.enterContext(mock.patch("reelskit.cli.fillers.find_words", return_value=WORDS))
        touch(PROJECT / TALK)
        (PROJECT / "data").mkdir(parents=True)

    def run_fillers(self, *options: str, code: int = 0) -> dict[str, Any]:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(["fillers", str(PROJECT), *options, "--json"]), code, output.getvalue())
        answer: dict[str, Any] = json.loads(output.getvalue())
        return answer

    def problem(self, *options: str) -> tuple[str, str]:
        message = self.run_fillers(*options, code=2)["messages"][-1]
        return message["code"], message["text"]

    def write(self, *parts: dict[str, Any]) -> None:
        touch(LIST, json.dumps({"cuts": parts}).encode())

    def parts(self) -> list[tuple[float, float, str]]:
        cuts = json.loads(LIST.read_bytes())["cuts"]
        return [(cut["from"], cut["to"], cut.get("note", "")) for cut in cuts]

    def test_marks_are_saved_and_nothing_is_cut(self) -> None:
        answer = self.run_fillers("--language", "en", "--file", TALK)
        take, filler = (0, 1.9, "repeated take: We open at"), (2.9, 3.5, "filler: um,")
        self.assertEqual(self.parts(), [take, (1.9, 2.9, ""), filler, (3.5, 6, "")])
        first = {"part": 1, "file": TALK, "from": 0, "to": 1.9, "reason": "repeated take", "text": "We open at"}
        self.assertEqual((answer["data"]["marks"][0], len(answer["data"]["marks"])), (first, 2))
        self.assertEqual(answer["files"], [str(LIST)])
        texts = [message["text"] for message in answer["messages"]]
        self.assertIn(f"1 filler word and 1 repeated take marked, 2.5 s: {LIST}", texts)
        self.listen.assert_called_once_with(PROJECT / TALK, "small", "en", "Um, uh, uhm, ah, er, erm, hm.")

    def test_only_what_is_still_marked_is_taken_out_after_a_yes(self) -> None:
        self.run_fillers("--language", "en", "--file", TALK)
        text = LIST.read_text("utf-8")
        LIST.write_text(text.replace("repeated take: We open at", "I like this one"), "utf-8")
        self.assertEqual(self.problem("--remove")[0], "argument.no_answer")
        self.assertEqual(len(self.parts()), 4)
        answer = self.run_fillers("--remove", "--yes")
        self.assertEqual(self.parts(), [(0, 1.9, "I like this one"), (1.9, 2.9, ""), (3.5, 6, "")])
        self.assertEqual(answer["files"], [str(LIST.with_name("cuts.backup-1.json")), str(LIST)])
        codes = [message["code"] for message in answer["messages"]]
        self.assertEqual(codes, ["output.table", "fillers.old_list", "fillers.removed", "fillers.clip"])
        codes = [message["code"] for message in self.run_fillers("--remove")["messages"]]
        self.assertEqual(codes, ["fillers.no_marks"])

    def test_answer_no_keeps_the_list(self) -> None:
        self.write({"file": TALK, "from": 0, "to": 2}, {"file": TALK, "from": 2, "to": 3, "note": "filler: um"})
        output = io.StringIO()
        with contextlib.redirect_stdout(output), mock.patch("builtins.input", return_value="n") as question:
            self.assertEqual(main(["fillers", str(PROJECT), "--remove"]), 1)
        self.assertIn("Take 1 marked part (1.0 s) out of the cut list?", question.call_args.args[0])
        self.assertIn("the marks stay in the list", output.getvalue())
        self.assertEqual(len(self.parts()), 2)

    def test_list_of_which_nothing_would_stay(self) -> None:
        self.write({"file": TALK, "from": 0, "to": 2, "note": "filler: um"})
        self.assertEqual(self.problem("--remove", "--yes")[0], "fillers.all_marked")
        self.assertEqual(len(self.parts()), 1)

    def test_transcript_replaces_the_speech_model(self) -> None:
        self.write({"file": TALK, "from": 0, "to": 2})
        cue = b"WEBVTT\n\n00:00.500 --> 00:02.000\nHello <00:01.000>um\n"
        touch(Path("talk.vtt"), cue)
        self.run_fillers("--language", "en", "--transcript", "talk.vtt")
        self.assertEqual(self.parts(), [(0, 1, ""), (1, 2, "filler: um")])
        self.listen.assert_not_called()
        self.write({"file": TALK, "from": 0, "to": 2}, {"file": "video/oven.mp4", "from": 0, "to": 2})
        found = self.problem("--language", "en", "--transcript", "talk.vtt")
        self.assertEqual(found[0], "fillers.one_recording")
        self.assertIn("video/oven.mp4 and video/talk.mp4", found[1])

    def test_recordings_without_words(self) -> None:
        touch(PROJECT / "video" / "oven.mp4")
        self.write({"file": "video/oven.mp4", "from": 0, "to": 2}, {"file": TALK, "from": 2.5, "to": 6})
        self.listen.side_effect = lambda file, *_: WORDS if file.name == "talk.mp4" else []
        codes = [message["code"] for message in self.run_fillers("--language", "en")["messages"]]
        expected = ["speech.listening", "speech.listening", "fillers.no_words", "output.table", "fillers.old_list"]
        self.assertEqual(codes, [*expected, "fillers.marked", "fillers.next"])
        self.listen.side_effect = None
        self.listen.return_value = []
        self.assertEqual(self.problem("--language", "en")[0], "speech.no_words")

    def test_recording_without_sound_is_not_heard(self) -> None:
        self.write({"file": TALK, "from": 0, "to": 2})
        silent = mock.Mock(channels=0, file=PROJECT / TALK)
        with mock.patch("reelskit.cli.fillers.read_recordings", return_value=({TALK: silent}, [])):
            self.assertEqual(self.problem("--language", "en")[0], "speech.no_words")
        self.listen.assert_not_called()

    def test_words_of_a_project_must_be_lists(self) -> None:
        touch(PROJECT / "data" / "fillers.json", b'{"en": "like"}')
        self.assertEqual(self.problem("--language", "en", "--file", TALK)[0], "fillers.wrong_list")

    def test_other_language_needs_a_list(self) -> None:
        self.listen.return_value = [SpokenWord("Äh,", 1, 1.5), SpokenWord("Brot", 1.5, 2)]
        found = self.run_fillers("--language", "de", "--file", TALK)
        self.assertEqual(found["messages"][0]["code"], "fillers.unknown")
        self.assertEqual(self.listen.call_args.args[-1], "")
        self.assertEqual(self.parts(), [(0, 6, "")])
        touch(PROJECT / "data" / "fillers.json", '{"de": ["äh"]}'.encode())
        self.run_fillers("--language", "de")
        self.assertEqual(self.parts()[1], (0.9, 1.5, "filler: Äh,"))

    def test_wrong_use_changes_nothing(self) -> None:
        touch(PROJECT / "video" / "cut-01.mp4")
        for options, code in (
            ((), "fillers.no_language"),
            (("--language", "en"), "fillers.no_list"),
            (("--language", "en", "--file", "talk.mp4"), "fillers.no_recording"),
            (("--language", "en", "--file", "video/cut-01.mp4"), "fillers.no_recording"),
            (("--language", "en", "--model", "tiny", "--transcript", "a.vtt"), "fillers.options"),
            (("--remove", "--file", TALK), "fillers.options"),
        ):
            with self.subTest(options=options):
                self.assertEqual(self.problem(*options)[0], code)
        self.assertFalse(LIST.exists())
        self.write({"file": "video/broken.mp4", "from": 0, "to": 2})
        self.assertEqual(self.problem("--language", "en")[0], "cuts.no_recording")

    def test_path_from_the_folder_of_reels_is_saved_for_the_project(self) -> None:
        self.run_fillers("--language", "en", "--file", (PROJECT / TALK).as_posix())
        self.assertEqual({cut["file"] for cut in json.loads(LIST.read_bytes())["cuts"]}, {TALK})

    def test_model_that_nobody_wants_to_load(self) -> None:
        with mock.patch("reelskit.cli.speech.prepare", return_value=False):
            self.run_fillers("--language", "en", "--file", TALK, code=1)
        self.assertFalse(LIST.exists())


if __name__ == "__main__":
    unittest.main()
