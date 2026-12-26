import contextlib
import io
import json
import tempfile
import unittest
from itertools import combinations
from pathlib import Path
from typing import Any

from reelskit.cli.app import main
from reelskit.project.captions import Caption, CaptionFile, Word, load_file, save
from reelskit.project.config import check_project, warnings
from reelskit.project.speaker_names import read_names, summary, with_keys
from reelskit.project.speaker_notes import speaker_notes
from reelskit.project.speakers import (
    COLORS,
    OUTLINE_COLOR,
    TEXT_COLOR,
    Speaker,
    color_problems,
    contrast,
    free_color,
    new_key,
)
from reelskit.project.theme import color_distance
from reelskit.schema import SpecError
from reelskit.standards import MIN_TEXT_CONTRAST, SPEAKER_COLOR_DISTANCE
from support import touch

ANNA, JAN = Speaker("Anna", "#FFFFFF"), Speaker("Jan", "#00FFFF")


def spoken(*lines: tuple[str | None, str]) -> list[Caption]:
    return [Caption(index, index + 1, text, (), speaker) for index, (speaker, text) in enumerate(lines)]


def read(*texts: str) -> list[tuple[str | None, str]]:
    return [(caption.speaker, caption.text) for caption in read_names(spoken(*((None, text) for text in texts)))]


class ColorTests(unittest.TestCase):
    def test_contrast_is_the_one_of_wcag(self) -> None:
        self.assertAlmostEqual(contrast("#000000", "#FFFFFF"), 21)
        self.assertAlmostEqual(contrast("#777777", "#FFFFFF"), 4.48, 2)
        self.assertEqual(contrast("#767676", "#FFFFFF"), contrast("#FFFFFF", "#767676"))

    def test_ready_colors_are_readable_and_far_from_each_other(self) -> None:
        for color in COLORS:
            self.assertGreaterEqual(contrast(color, OUTLINE_COLOR), 3 * MIN_TEXT_CONTRAST, color)
        for first, second in combinations(COLORS, 2):
            self.assertGreaterEqual(color_distance(first, second), SPEAKER_COLOR_DISTANCE, (first, second))

    def test_every_person_gets_a_color_that_nobody_has(self) -> None:
        self.assertEqual(free_color([]), COLORS[0])
        self.assertEqual(free_color([Speaker("Jan", COLORS[1].lower()), Speaker("Ewa"), ANNA]), COLORS[2])
        self.assertIsNone(free_color([Speaker("A", color) for color in COLORS]))

    def test_same_and_unreadable_colors_are_named_by_their_keys(self) -> None:
        people = {"anna": ANNA, "ewa": Speaker("Ewa"), "jan": Speaker("Jan", "#1A1AFF")}
        same, unreadable = color_problems(people, "#FFFFF0", ("#000000", "box_color"))
        self.assertEqual(
            same,
            "speakers anna and ewa have almost the same color, #FFFFFF and #FFFFF0: "
            "choose colors that a viewer can tell apart",
        )
        self.assertEqual(
            unreadable,
            "speaker jan: #1A1AFF is hard to read on box_color #000000, the contrast is 2.6 and text needs 4.5",
        )
        self.assertEqual(color_problems({"anna": ANNA, "jan": JAN}, TEXT_COLOR, None), [])


class FileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory()), "captions.json")

    def write(self, speakers: Any, *lines: tuple[str | None, str]) -> None:
        captions = [{"start": item.start, "end": item.end, "text": item.text} for item in spoken(*lines)]
        named = [item | {"speaker": key} for item, (key, _) in zip(captions, lines, strict=True)]
        self.path.write_text(json.dumps({"speakers": speakers, "captions": named}), encoding="utf-8")

    def assert_problem(self, problem: str) -> None:
        with self.assertRaises(SpecError) as caught:
            load_file(self.path)
        self.assertEqual(caught.exception.problems, [f"captions.json: {problem}"])

    def test_saved_people_are_read_again(self) -> None:
        people = {"anna": Speaker("Anna", "#FFFF00", "left"), "jan": Speaker("Jan")}
        captions = spoken(("anna", "Hi"), (None, "Music"), ("jan", "Hello"))
        save(self.path, captions, people)
        self.assertEqual(load_file(self.path), CaptionFile(tuple(captions), people))
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(saved["speakers"]["jan"], {"name": "Jan"})
        self.assertNotIn("speaker", saved["captions"][1])

    def test_captions_without_people_are_saved_as_before(self) -> None:
        save(self.path, spoken((None, "Hi")))
        self.assertEqual(
            json.loads(self.path.read_text(encoding="utf-8")), {"captions": [{"start": 0, "end": 1, "text": "Hi"}]}
        )

    def test_unknown_person_is_reported_once_with_the_known_ones(self) -> None:
        self.write({"anna": {"name": "Anna"}}, ("ana", "A"), ("anna", "B"), ("ana", "C"))
        self.assert_problem("caption 1, the first of 2: speaker 'ana' is not in speakers, it has anna")
        self.write({}, ("ana", "A"))
        self.assert_problem(
            'caption 1: speaker \'ana\' is not in speakers, add "speakers": {"ana": {"name": "ana"}} to the file'
        )

    def test_wrong_fields_of_a_person_are_named(self) -> None:
        for person, problem in (
            ({"name": "Anna", "color": "red"}, "speakers anna: invalid color: red, write it as #RRGGBB"),
            ({"name": "Anna", "side": "top"}, "speakers anna: unknown side 'top', use one of: left, right"),
            ({"name": "Anna\nMaria"}, "speakers anna: name must be one line of text"),
            ({"name": 5}, "speakers anna: name must be text"),
            ("Anna", "speakers anna must be an object"),
        ):
            with self.subTest(problem):
                self.write({"anna": person}, ("anna", "A"))
                self.assert_problem(problem)
        self.write(["anna"], (None, "A"))
        self.assert_problem("speakers must be an object")

    def test_key_fits_in_a_css_class(self) -> None:
        self.write({"a b": {"name": "Anna"}}, ("a b", "A"))
        self.assert_problem("speakers: the key 'a b' may have only letters from a to z, digits, - and _")
        for name, key in (
            ("Łukasz Żak", "lukasz-zak"),
            ("ANNA", "anna"),
            ("李", "speaker"),
            ("O'Neil (2)", "o-neil-2"),
        ):
            self.assertEqual(new_key(name, ()), key)
        self.assertEqual(new_key("Anna", ("anna", "anna-2")), "anna-3")


class NameTests(unittest.TestCase):
    def test_a_name_counts_until_another_person_speaks(self) -> None:
        self.assertEqual(
            read("ANNA: Hello!", "How are you?", ">> JAN NOWAK: Fine.\nAnd you?", "- Good.", "Bye."),
            [
                ("ANNA", "Hello!"),
                ("ANNA", "How are you?"),
                ("JAN NOWAK", "Fine.\nAnd you?"),
                (None, "- Good."),
                (None, "Bye."),
            ],
        )

    def test_a_caption_with_two_people_keeps_their_names(self) -> None:
        both = "ANNA: Yes!\nJAN: No!"
        self.assertEqual(read("ANNA: Well?", both, "Wait."), [("ANNA", "Well?"), (None, both), ("JAN", "Wait.")])

    def test_words_that_are_no_names_stay(self) -> None:
        for texts in (
            ("NOTE: read this", "Hello"),
            ("Remember: read this", "Note: and this"),
            ("It starts at 10:30", "It ends at 11:30"),
            ("THIS IS A LONG SENTENCE: yes", "THIS IS A LONG SENTENCE: no"),
            ("ANNA:Hello", "JAN:Hello"),
            ("HTTP://a.pl", "HTTP://b.pl"),
        ):
            with self.subTest(texts):
                self.assertEqual(read(*texts), [(None, text) for text in texts])

    def test_words_with_times_lose_the_name_too(self) -> None:
        words = tuple(Word(text, index / 10) for index, text in enumerate(("JAN", "NOWAK:", "Hi", "there")))
        captions = [Caption(0, 1, "JAN NOWAK: Hi there", words), Caption(1, 2, "ANNA: Hi")]
        self.assertEqual(read_names(captions)[0], Caption(0, 1, "Hi there", words[2:], "JAN NOWAK"))

    def test_voices_of_the_file_come_before_names_in_the_text(self) -> None:
        captions = spoken(("Anna", "ROMEO: where?"), (None, "JULIET: here"))
        self.assertIs(read_names(captions), captions)

    def test_known_people_keep_their_look(self) -> None:
        known = {"host": Speaker("Anna", "#00FF00", "left"), "ewa": Speaker("Ewa")}
        file = with_keys(spoken(("ANNA", "A"), ("Jan", "B"), (None, "C")), known)
        self.assertEqual(file.speakers, {"host": known["host"], "jan": Speaker("Jan", COLORS[0])})
        self.assertEqual([caption.speaker for caption in file.captions], ["host", "jan", None])

    def test_summary_counts_everybody(self) -> None:
        file = with_keys(spoken(("Anna", "A"), ("Jan", "B"), (None, "C"), ("Anna", "D")), {})
        self.assertEqual(
            summary(file), "captions of each speaker: Anna 2, Jan 1, without a speaker 1, the first is caption 3"
        )


class ProjectTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.project = Path("reel")
        reel = {"slug": "reel", "format": "9:16", "duration_s": 4, "elements": []}
        touch(self.project / "data/reel.json", json.dumps(reel).encode())
        self.target = self.project / "data/captions.json"

    def run_command(self, *arguments: str) -> tuple[int, str]:
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = main(["captions", str(self.project), *arguments])
        return code, output.getvalue()

    def film(self, style: Any = None, **fields: Any) -> list[str]:
        style = {"file": self.target.as_posix()} if style is None else style
        spec = {"background": "#101010", "scenes": [{"start": 0, "end": 4, "text": "A"}], "captions": style} | fields
        touch(self.project / "data/film.json", json.dumps(spec).encode())
        return speaker_notes(self.project, {"anna": Speaker("Anna"), "jan": Speaker("Jan", "#FFFF00")})

    def test_import_gives_two_people_two_colors(self) -> None:
        first = "1\n00:00:00,000 --> 00:00:01,000\nANNA: Hi *you*\n\n"
        text = f"{first}2\n00:00:01,000 --> 00:00:02,000\nŁUKASZ: Hello\n"
        touch(Path("talk.srt"), text.encode())
        code, output = self.run_command("talk.srt")
        self.assertEqual(code, 0, output)
        self.assertIn("Note: captions of each speaker: ANNA 1, ŁUKASZ 1.\n", output)
        file = load_file(self.target)
        self.assertEqual(file.speakers, {"anna": Speaker("ANNA", "#FFFFFF"), "lukasz": Speaker("ŁUKASZ", "#00FFFF")})
        self.assertEqual([caption.text for caption in file.captions], ["Hi *you*", "Hello"])

        chosen = {"anna": Speaker("Anna", "#FFFF00", "left"), "lukasz": Speaker("Łukasz", "#00FF00")}
        save(self.target, list(file.captions), chosen)
        self.assertEqual(self.run_command("talk.srt")[0], 0)
        touch(Path("talk.vtt"), b"WEBVTT\n\n00:00.000 --> 00:01.000\n<v Anna>Bye\n")
        code, output = self.run_command("talk.vtt")
        self.assertEqual((code, load_file(self.target).speakers), (2, chosen))
        self.assertIn("holds other captions, add --replace", output)
        self.assertEqual(self.run_command("talk.vtt", "--replace")[0], 0)
        self.assertEqual(load_file(self.target).speakers, {"anna": chosen["anna"]})

    def test_wrong_colors_are_only_notes(self) -> None:
        save(self.target, spoken(("anna", "A"), ("jan", "B")), {"anna": ANNA, "jan": Speaker("Jan", "#FEFEFE")})
        code, output = self.run_command()
        self.assertEqual(code, 0, output)
        self.assertIn("speakers anna and jan have almost the same color", output)
        self.assertIn("captions.json: speakers anna and jan have", "\n".join(warnings(self.project)))

    def test_unknown_person_stops_the_check_of_the_project(self) -> None:
        self.target.write_text(
            json.dumps({"captions": [{"start": 0, "end": 1, "text": "A", "speaker": "anna"}]}), encoding="utf-8"
        )
        self.assertIn("speaker 'anna' is not in speakers", "\n".join(check_project(self.project)))
        self.assertEqual(self.run_command()[0], 2)

    def test_text_film_is_checked_with_its_own_colors(self) -> None:
        file = {"file": self.target.as_posix()}
        self.assertEqual(self.film(), [])
        self.assertEqual(len(self.film(file | {"color": "#FFFF00"})), 1)
        self.assertIn("jan: #FFFF00 is hard to read on background #EEEEEE", self.film(background="#EEEEEE")[1])
        notes = self.film(file | {"box_color": "#FFFFFF", "color": "#000000"})
        self.assertEqual(
            [note.partition(",")[0] for note in notes], ["speaker jan: #FFFF00 is hard to read on box_color #FFFFFF"]
        )
        clip = [{"start": 0, "end": 4, "clip": {"file": "a.mp4"}}]
        self.assertEqual(self.film(background="#EEEEEE", scenes=clip), [])

    def test_text_film_with_a_wrong_color_has_only_its_own_message(self) -> None:
        for fields in ({"background": "red"}, {"scenes": 5}, {"style": {"color": "red"}}, {"style": "left"}):
            with self.subTest(fields):
                self.assertEqual(self.film(**fields), [])


if __name__ == "__main__":
    unittest.main()
