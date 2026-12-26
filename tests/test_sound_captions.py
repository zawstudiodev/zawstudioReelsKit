import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.cli.app import main
from reelskit.project.caption_edit import Edit, apply
from reelskit.project.caption_marks import is_sound
from reelskit.project.captions import (
    SOUND,
    Caption,
    load_file,
    reading_problems,
    save,
    text_problems,
)
from reelskit.project.config import warnings
from reelskit.project.sound_captions import propose, with_kinds
from reelskit.project.speaker_names import read_names, summary, with_keys
from reelskit.project.timeline import Beats, Timeline
from reelskit.sound.levels import Hit, Levels
from support import scene, touch

LOUD, QUIET = -10, -90
SRT = """1
00:00:00,000 --> 00:00:01,000
[door slams]

2
00:00:01,000 --> 00:00:02,000
ANNA: Who is there?

3
00:00:02,000 --> 00:00:03,000
[footsteps]
[Anna gasps]

4
00:00:03,000 --> 00:00:04,000
[laughs] JAN is it!
"""
VTT = """WEBVTT

00:00.000 --> 00:01.000
<i>[tense piano music]</i>

00:01.000 --> 00:02.000
<v Anna>[laughs]

00:02.000 --> 00:03.000
<v Jan>Come in
"""


def sound(start: float, end: float, text: str = "[door slams]", speaker: str | None = None) -> Caption:
    return Caption(start, end, text, (), speaker, SOUND)


def levels(*parts: tuple[float, float]) -> Levels:
    """Build levels from pairs of a length in seconds and a level in decibels."""
    steps = tuple(level for length, level in parts for _ in range(round(length * 100)))
    return Levels(steps, steps)


class KindTests(unittest.TestCase):
    def test_only_descriptions_in_brackets_are_sounds(self) -> None:
        for text in ("[door slams]", " [footsteps]\n[Anna gasps] ", "*[thunder]*", "[♪ 90s pop music]", "[śmiech]"):
            self.assertTrue(is_sound(text), text)
        for text in ("Hello", "[laughs] Yes!", "Yes! [laughs]", "door slams", "(door slams)", "[]", "[...]", "[a", ""):
            self.assertFalse(is_sound(text), text)

    def test_kind_of_an_import_follows_the_brackets(self) -> None:
        kinds = [caption.kind for caption in with_kinds([Caption(0, 1, "[laughs]"), Caption(1, 2, "[laughs] Yes!")])]
        self.assertEqual(kinds, ["sound", "speech"])

    def test_sound_without_brackets_is_a_problem(self) -> None:
        problems = text_problems([sound(0, 1, "door slams"), sound(1, 2, "[...]"), sound(2, 3), sound(3, 4, "")])
        advice = "describe the sound in square brackets, such as [door slams]"
        self.assertEqual(
            problems,
            [
                f"caption 1 (0:00.000 to 0:01.000): {advice}",
                f"caption 2 (0:01.000 to 0:02.000): {advice}",
                "caption 4 (0:03.000 to 0:04.000): has no text",
            ],
        )

    def test_unknown_kind_is_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, "^kind must be one of: speech, sound$"):
            Caption(0, 1, "Hello", kind="music")


class ReadingTests(unittest.TestCase):
    def test_sounds_do_not_count_as_speech_that_is_too_fast(self) -> None:
        long = "[a long and very detailed description of a sound]"
        self.assertEqual(len(reading_problems([Caption(0, 1, long)])), 1)
        self.assertEqual(reading_problems([sound(0, 1, long)]), [])

    def test_a_sound_does_not_join_the_words_around_it(self) -> None:
        words = [Caption(0, 0.5, "Now"), sound(0.5, 1, "[a very long crash]"), Caption(1, 1.5, "go")]
        self.assertEqual(reading_problems(words), [])

    def test_a_short_sound_stays_alone(self) -> None:
        items = [
            {"start": 0, "end": 1, "text": "Who"},
            {"start": 1, "end": 1.2, "text": "[door slams]", "kind": "sound"},
            {"start": 1.2, "end": 2, "text": "is"},
        ]
        result = apply({"captions": items}, Edit(shortest=0.5), 4)
        self.assertEqual([part.values for part in result.parts], items)
        self.assertIn("the description of a sound stays alone", "\n".join(result.notes))


class NameTests(unittest.TestCase):
    def test_a_sound_between_two_lines_of_a_person_has_no_speaker(self) -> None:
        texts = ("ANNA: Hello", "[door slams]", "Who is there?", "JAN: [laughs]", "Me.")
        captions = read_names([Caption(second, second + 1, text) for second, text in enumerate(texts)])
        self.assertEqual([caption.speaker for caption in captions], ["ANNA", None, "ANNA", "JAN", "JAN"])
        self.assertEqual(captions[3].text, "[laughs]")

    def test_a_sound_is_not_a_caption_without_a_speaker(self) -> None:
        file = with_keys([Caption(0, 1, "Hi", (), "Anna"), sound(1, 2), sound(2, 3, "[laughs]", "Anna")], {})
        self.assertEqual(summary(file), "captions of each speaker: Anna 2")


class ProposalTests(unittest.TestCase):
    def places(self, *args: Any, music: bool = True) -> list[tuple[float, float, str]]:
        found = propose(*args, plays_music=music)
        self.assertTrue(all(item.caption.kind == SOUND for item in found))
        return [(item.caption.start, item.caption.end, item.caption.text) for item in found]

    def test_music_is_proposed_once_where_it_begins(self) -> None:
        film = levels((1, QUIET), (6, LOUD), (1, QUIET), (4, LOUD))
        self.assertEqual(self.places(film, (), 12, []), [(1, 4, "[music]"), (8, 11, "[music]")])
        self.assertEqual(self.places(film, (), 12, [], music=False)[0], (1, 4, "[...]"))

    def test_first_free_second_is_used_and_captions_are_never_covered(self) -> None:
        film = levels((10, LOUD))
        speech = [Caption(0.5, 4, "A"), Caption(4.9, 7, "B"), Caption(8.5, 10, "C")]
        self.assertEqual(self.places(film, (), 10, speech), [(7, 8.5, "[music]")])
        self.assertEqual(self.places(film, (), 10, [Caption(0, 10, "A")]), [])

    def test_a_sound_is_described_when_a_caption_names_it_at_its_start(self) -> None:
        film = levels((1, QUIET), (9, LOUD))
        self.assertEqual(self.places(film, (), 10, [sound(1, 3)]), [])
        self.assertEqual(self.places(film, (), 10, [Caption(0.5, 3, "A"), sound(3, 4)]), [])
        self.assertEqual(self.places(film, (), 10, [sound(6, 7, "[door slams]")]), [(1, 4, "[music]")])
        self.assertEqual(self.places(film, (), 10, [sound(0, 1)]), [(1, 4, "[music]")])

    def test_only_a_hit_far_from_others_is_a_sound(self) -> None:
        film = levels((2, QUIET), (0.3, LOUD), (7.7, QUIET))
        self.assertEqual(self.places(film, (Hit(2, 1),), 10, []), [(2, 3.5, "[...]")])
        self.assertEqual(self.places(film, (Hit(2, 1), Hit(2.5, 1)), 10, []), [])
        self.assertEqual(self.places(film, (Hit(2, 1),), 10, [Caption(1, 2.2, "A")]), [])
        self.assertEqual(self.places(film, (Hit(2, 1),), 10, [Caption(3.1, 5, "A")]), [(2, 3.1, "[...]")])
        self.assertEqual(self.places(film, (Hit(9.5, 1),), 10, []), [])

    def test_hit_inside_a_proposed_sound_is_not_proposed_again(self) -> None:
        reasons = [item.reason for item in propose(levels((8, LOUD)), (Hit(1, 1), Hit(5, 1)), 8, [], plays_music=True)]
        self.assertEqual(reasons, ["sound without a caption", "a single hit"])

    def test_silent_film_has_nothing_to_describe(self) -> None:
        self.assertEqual(self.places(levels((4, QUIET)), (), 4, []), [])


class ProjectTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.project = Path("reel")
        self.write("reel.json", {"slug": "reel", "format": "9:16", "duration_s": 4, "elements": []})
        self.target = self.project / "data/captions.json"

    def write(self, name: str, content: dict[str, Any]) -> None:
        touch(self.project / "data" / name, json.dumps(content).encode())

    def film(self, **fields: Any) -> None:
        spec = {"duration_s": 4, "size": [1080, 1920], "background": "#000000", "font": "main.ttf"}
        self.write("film.json", spec | {"scenes": [scene()]} | fields)

    def run_command(self, *arguments: str) -> tuple[int, str]:
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = main(["captions", str(self.project), *arguments])
        return code, output.getvalue()

    def test_import_knows_the_sounds_of_srt_and_webvtt(self) -> None:
        for name, text, kinds in (
            ("talk.srt", SRT, ["sound", "speech", "sound", "speech"]),
            ("talk.vtt", VTT, ["sound", "sound", "speech"]),
        ):
            with self.subTest(name):
                touch(Path(name), text.encode())
                code, output = self.run_command(name, "--replace")
                self.assertEqual(code, 0, output)
                file = load_file(self.target)
                self.assertEqual([caption.kind for caption in file.captions], kinds)
                self.assertEqual(self.run_command(name)[0], 0, "the same file is not new captions")
        self.assertEqual(file.captions[1], sound(1, 2, "[laughs]", "anna"))

    def test_kind_of_speech_is_not_saved(self) -> None:
        save(self.target, [Caption(0, 1, "Hi"), sound(1, 2)])
        saved = json.loads(self.target.read_text(encoding="utf-8"))["captions"]
        self.assertEqual(saved[0], {"start": 0, "end": 1, "text": "Hi"})
        self.assertEqual(saved[1], {"start": 1, "end": 2, "text": "[door slams]", "kind": "sound"})

    def test_a_sound_gets_no_key_words(self) -> None:
        self.write("captions.json", {"captions": [{"start": 0, "end": 2, "text": "[90s TV music]", "kind": "sound"}]})
        self.assertIn("no key words to suggest", self.run_command("--suggest-keywords")[1])

    def missing_captions(self) -> list[str]:
        return [note for note in warnings(self.project) if "cannot hear" in note]

    def test_check_warns_about_an_animated_film_with_sound_and_no_captions(self) -> None:
        self.write("motion.json", {"page": "reel/page.html", "duration": 4})
        self.assertEqual(self.missing_captions(), [])
        self.write("motion.json", {"page": "reel/page.html", "duration": 4, "score": "reel/score.py"})
        command = f"reels captions {self.project}"
        self.assertEqual(
            self.missing_captions(),
            [
                "motion.json: the film has sound but no captions for people who cannot hear it: "
                f"`{command} <file>` imports them, and `{command} --suggest-sounds` finds sounds to describe"
            ],
        )
        save(self.target, [])
        self.assertEqual(len(self.missing_captions()), 1)
        save(self.target, [sound(0, 2, "[upbeat music]")])
        self.assertEqual(self.missing_captions(), [])

    def test_check_warns_about_a_text_film_that_does_not_show_its_captions(self) -> None:
        self.enterContext(mock.patch("reelskit.project.config.check_project", return_value=[]))
        clip = {"start": 0, "end": 4, "clip": {"file": "a.mp4"}}
        save(self.target, [sound(0, 2, "[upbeat music]")])
        for fields, expected in (
            ({}, 0),
            ({"scenes": [clip]}, 0),
            ({"scenes": [clip | {"clip": {"file": "a.mp4", "volume": 1}}]}, 1),
            ({"voice": {"file": "a.wav"}}, 1),
            ({"voice": {"file": "a.wav"}, "captions": {"file": self.target.as_posix()}}, 0),
        ):
            with self.subTest(fields):
                self.film(**fields)
                notes = self.missing_captions()
                self.assertEqual(len(notes), expected)
                self.assertTrue(all("`captions` in film.json shows them" in note for note in notes))

    def suggest(self, film: Levels, texts: dict[str, list[Caption]]) -> tuple[int, str]:
        length = len(film.peaks) / 100
        timeline = Timeline("reel", length, film, (), "the score", None, "unknown", texts, Beats())
        with (
            mock.patch("reelskit.cli.caption_sounds.read_timeline", return_value=timeline),
            mock.patch("reelskit.cli.checks.require_renderable"),
        ):
            return self.run_command("--suggest-sounds", "--json")

    def test_suggestions_are_shown_and_never_saved(self) -> None:
        self.write("motion.json", {"page": "reel/page.html", "duration": 8, "score": "reel/score.py"})
        code, output = self.suggest(levels((8, LOUD)), {})
        values = json.loads(output)["data"]
        entry = {"start": 0, "end": 3, "text": "[music]", "kind": "sound", "reason": "sound without a caption"}
        self.assertEqual((code, values["sounds"], values["sound_source"]), (0, [entry], "the score"))
        self.assertIn("1 sound without a caption, nothing was saved", output)
        self.assertFalse(self.target.exists())
        code, output = self.suggest(levels((8, LOUD)), {"captions": [Caption(0, 7.5, "A")]})
        self.assertEqual((code, json.loads(output)["data"]["sounds"]), (0, []))
        self.assertIn("no sound without a caption was found", output)

    def test_the_sound_of_a_clip_is_not_called_music(self) -> None:
        for fields, text in (
            ({"scenes": [{"start": 0, "end": 4, "clip": {"file": "a.mp4", "volume": 1}}]}, "[...]"),
            ({"voice": {"file": "a.wav"}}, "[...]"),
            ({"voice": {"file": "a.wav"}, "music": {"file": "b.wav"}}, "[music]"),
        ):
            with self.subTest(fields):
                self.film(**fields)
                data = json.loads(self.suggest(levels((4, LOUD)), {})[1])["data"]
                self.assertEqual(data["sounds"][0]["text"], text)

    def test_wrong_uses_are_explained(self) -> None:
        self.film()
        code, output = self.run_command("--suggest-sounds")
        self.assertEqual(code, 2)
        self.assertIn("film.json: no sound of its own, only the plain tone of a text film, nothing to describe", output)
        for option in (["talk.srt"], ["--replace"], ["--shift", "1"], ["--mark-keywords"]):
            with self.subTest(option):
                code, output = self.run_command("--suggest-sounds", *option)
                self.assertEqual(code, 2)
                self.assertIn("--suggest-sounds works alone", output)


if __name__ == "__main__":
    unittest.main()
