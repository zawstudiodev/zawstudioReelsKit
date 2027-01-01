from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
import unittest.mock as mock
from pathlib import Path

from reelskit.cli.app import main
from reelskit.film.captions import with_captions
from reelskit.project import captions, sound_captions
from reelskit.project.caption_formats import parse
from reelskit.project.captions import Caption, export, reading_problems, text_problems
from reelskit.project.config import warnings
from reelskit.sound.cues import Cue
from support import film_spec, scene

SRT = "1\n00:00:00,000 --> 00:00:01,000\n[upbeat music]\n\n2\n00:00:01,000 --> 00:00:02,000\nHi [all]\n"
SOUND = Caption(0, 0.2, "[loud applause and cheering]", kind="sound")


class CaptionTest(unittest.TestCase):
    def test_import_and_export_of_both_formats_keep_sounds(self) -> None:
        found, problems = parse(SRT, ".srt")
        self.assertEqual(problems, [])
        self.assertEqual([item.kind for item in found], ["sound", "speech"])
        for webvtt, suffix in ((False, ".srt"), (True, ".vtt")):
            with self.subTest(suffix=suffix):
                self.assertEqual(parse(export(found, webvtt=webvtt), suffix), (found, []))

    def test_sounds_do_not_count_for_the_reading_speed(self) -> None:
        self.assertEqual(reading_problems([SOUND]), [])

    def test_a_sound_needs_brackets(self) -> None:
        self.assertIn("square brackets", text_problems([Caption(0, 1, "music", kind="sound")])[0])

    def test_file_keeps_the_kind_of_sounds_only(self) -> None:
        self.assertEqual(captions.to_values(SOUND)["kind"], "sound")
        self.assertNotIn("kind", captions.to_values(Caption(0, 1, "Hi")))

    def test_text_film_draws_sounds_smaller(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            captions.save(Path(folder) / "captions.json", [SOUND, Caption(1, 2, "Hi")])
            spec = film_spec(captions={"file": "captions.json", "size": 60})
            shown = with_captions(spec, Path(folder)).scenes[-2:]
            self.assertEqual([item.size for item in shown], [48, 60])


class SuggestionTest(unittest.TestCase):
    def test_tracks_and_music_are_suggested(self) -> None:
        tracks = [{"file": "audio/door_bell.wav", "role": "effect", "at": 1, "scene": "a"}]
        spec = film_spec(scenes=[scene(name="a", start=1)], music={"file": "m.mp3"}, tracks=tracks)
        found = sound_captions.suggestions(spec, Path())
        self.assertEqual([(item.at, item.text) for item in found], [(0, "[music]"), (2, "[door bell]")])

    def test_cues_that_repeat_are_named_once(self) -> None:
        cues = [Cue(0, "key"), Cue(0.1, "key"), Cue(0.2, "key"), Cue(3, "key")]
        self.assertEqual([item.at for item in sound_captions.from_cues(cues)], [0, 3])


class ProjectTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name)
        (self.project / "data").mkdir()
        self.write("reel.json", {"format": "9:16"})
        self.write("motion.json", {"page": "page.html", "duration": 3, "score": "score.py"})

    def write(self, name: str, content: object) -> None:
        (self.project / "data" / name).write_text(json.dumps(content), encoding="utf-8")

    def notes(self) -> list[str]:
        return [note for note in warnings(self.project) if "sound but no captions" in note]

    def test_check_warns_about_sound_without_captions(self) -> None:
        self.assertEqual(len(self.notes()), 1)
        self.write("captions.json", {"captions": [{"start": 0, "end": 2, "text": "[music]", "kind": "sound"}]})
        self.assertEqual(self.notes(), [])

    def test_check_warns_when_the_only_sounds_are_cues_of_the_page(self) -> None:
        self.enterContext(contextlib.chdir(self.project))
        self.write("motion.json", {"page": "film/film.html", "duration": 3})
        (self.project / "film").mkdir()
        (self.project / "film" / "film.html").write_text("<script type=module src=film.js></script>", "utf-8")
        script = self.project / "film" / "film.js"
        script.write_text("rescue(1);\n", "utf-8")
        self.assertEqual(self.notes(), [])
        script.write_text("cue(0.5, 'pop');\n", "utf-8")
        self.assertEqual(len(self.notes()), 1)

    def test_check_warns_when_a_countdown_ticks(self) -> None:
        self.enterContext(contextlib.chdir(self.project))
        self.write("motion.json", {"page": "film.html", "duration": 3})
        page = self.project / "film.html"
        page.write_text("countdown(stage, Math.round(3), { at: 1 });\n", "utf-8")
        self.assertEqual(self.notes(), [])
        page.write_text("countdown(stage, Math.round(3), {\n  at: 1,\n  tick: 'tick',\n});\n", "utf-8")
        self.assertEqual(len(self.notes()), 1)

    def test_check_warns_about_the_sound_of_a_composition(self) -> None:
        self.enterContext(contextlib.chdir(self.project))
        (self.project / "data" / "motion.json").unlink()
        self.write("film.json", {"duration_s": 3, "composition": "film/index.html"})
        (self.project / "film" / "node_modules").mkdir(parents=True)
        (self.project / "film" / "node_modules" / "player.js").write_text("<audio>", "utf-8")
        page = self.project / "film" / "index.html"
        page.write_text('<video src="a.mp4" muted></video>', "utf-8")
        self.assertEqual(self.notes(), [])
        for sound in ('<audio src="a.mp3"></audio>', '<video src="a.mp4"></video>', "<OffthreadVideo src={clip} />"):
            with self.subTest(sound=sound):
                page.write_text(sound, "utf-8")
                self.assertEqual(len(self.notes()), 1)
        self.write("captions.json", {"captions": [{"start": 0, "end": 2, "text": "[music]", "kind": "sound"}]})
        self.assertEqual(self.notes(), [])

    def test_suggestions_change_no_file(self) -> None:
        before = sorted(self.project.rglob("*"))
        output = io.StringIO()
        with contextlib.redirect_stdout(output), mock.patch.object(sound_captions, "read_cues", return_value=()):
            self.assertEqual(main(["captions", str(self.project), "--suggest-sounds"]), 0)
        self.assertIn("0:00.000 [music]", output.getvalue())
        self.assertEqual(sorted(self.project.rglob("*")), before)


if __name__ == "__main__":
    unittest.main()
