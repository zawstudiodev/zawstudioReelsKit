import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from reelskit.project import config, script
from reelskit.project.script import Slot
from reelskit.schema import SpecError
from support import FONT, scene, touch

FILM = {
    "duration_s": 6,
    "size": [1080, 1920],
    "background": "#000000",
    "font": FONT,
    "scenes": [scene(start=0, end=2), scene(start=2.5, end=6)],
}


class ScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.project = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.project / "data").mkdir()

    def load(self, *scenes: dict[str, Any], **fields: Any) -> script.Script:
        content = {"language": "en", "scenes": scenes or [{"name": "hook", "text": "One"}]} | fields
        touch(script.path_of(self.project), json.dumps(content).encode())
        return script.load(self.project)

    def problems(self, *scenes: dict[str, Any], **fields: Any) -> str:
        with self.assertRaises(SpecError) as caught:
            script.slots(self.project, self.load(*scenes, **fields))
        return "; ".join(caught.exception.problems)

    def film(self) -> None:
        touch(self.project / "data" / "film.json", json.dumps(FILM).encode())

    def test_missing_script_comes_with_an_example_that_works(self) -> None:
        with self.assertRaisesRegex(FileNotFoundError, "write there what the voice says, for example ") as caught:
            script.load(self.project)
        self.assertIn(script.EXAMPLE, str(caught.exception))
        self.film()
        self.assertEqual(script.slots(self.project, self.load(**json.loads(script.EXAMPLE))), [Slot(0, 2)])

    def test_line_holds_everything_that_changes_the_sound(self) -> None:
        spoken = self.load({"name": "hook", "text": " One\n two ", "seed": 3}, speed=1.1)
        line = spoken.line(spoken.scenes[0])
        self.assertEqual((line.text, line.language, line.model), ("One two", "en", "kokoro"))
        self.assertEqual((line.voice, line.speed, line.seed), ("af_heart", 1.1, 3))
        self.assertEqual(self.load(language="it", voice="im_nicola").voice, "im_nicola")

    def test_wrong_field_is_named(self) -> None:
        for fields, problem in (
            ({"model": "none"}, "script.json: unknown voice model 'none', use one of: kokoro, chatterbox"),
            ({"language": "pl"}, "script.json: kokoro does not speak 'pl', it knows: en, es, fr, hi, it, pt"),
            ({"voice": "me"}, "script.json: unknown voice 'me' for 'en', use one of: af_heart, "),
            ({"voice": "ff_siwis"}, "script.json: unknown voice 'ff_siwis' for 'en'"),
            ({"speed": 3}, "script.json: speed must be from 0.5 to 2, not 3"),
            ({"model": "chatterbox", "speed": 1.2}, "script.json: chatterbox has only its own speed"),
            ({"clone": "voice.wav"}, "script.json: unknown fields: clone"),
        ):
            with self.subTest(fields=fields):
                self.assertIn(problem, self.problems(**fields))
        with self.assertRaisesRegex(SpecError, "scenes is empty, add at least one scene"):
            self.load(scenes=[])

    def test_wrong_scene_is_named(self) -> None:
        for fields, problem in (
            ({"name": "My scene"}, "name must have only a-z, 0-9 and single hyphens and not be voice-over"),
            ({"name": "../../hook"}, "not '../../hook'"),
            ({"name": "voice-over"}, "not 'voice-over'"),
            ({"text": " ... "}, "text is empty"),
            ({"seed": -1}, "seed must be 0 or more, not -1"),
            ({"scene": 1, "start": 0}, "scene already gives the time, so leave out start and end"),
            ({"end": 2}, "end works only together with start"),
            ({"start": 2, "end": 2}, "start must be 0 or more and lower than end"),
            ({"start": -1}, "start must be 0 or more and lower than end"),
            ({"start": 0, "end": 0}, "start must be 0 or more and lower than end"),
        ):
            with self.subTest(fields=fields):
                problem = f"script.json: scenes item 1: {problem}" if not problem.startswith("not") else problem
                self.assertIn(problem, self.problems({"name": "hook", "text": "One"} | fields))
        twice = {"name": "hook", "text": "One"}
        self.assertIn("the name hook is used twice", self.problems(twice, twice))

    def test_scene_number_takes_the_time_from_the_film(self) -> None:
        self.film()
        spoken = self.load({"name": "a", "text": "A", "scene": 2}, {"name": "b", "text": "B"})
        self.assertEqual(script.slots(self.project, spoken), [Slot(2.5, 6), Slot()])
        self.assertIn(
            "script.json: a: scene must be from 1 to 2, as in film.json, not 3",
            self.problems({"name": "a", "text": "A", "scene": 3}),
        )

    def test_another_film_gives_the_times_in_the_script(self) -> None:
        spoken = self.load({"name": "a", "text": "A", "start": 0.5}, {"name": "b", "text": "B", "start": 2, "end": 4})
        self.assertEqual(script.slots(self.project, spoken), [Slot(0.5), Slot(2, 4)])
        problem = "script.json: a: scene needs a film.json with scenes, give start and end instead"
        self.assertEqual(self.problems({"name": "a", "text": "A", "scene": 1}), problem)

    def test_scenes_in_another_order_are_refused(self) -> None:
        self.film()
        first, second = {"name": "a", "text": "A", "scene": 2}, {"name": "b", "text": "B", "scene": 1}
        self.assertIn("script.json: b: starts before the scene above it", self.problems(first, second))

    def test_check_reports_the_script_with_the_other_files(self) -> None:
        self.film()
        touch(self.project / "data" / "reel.json", b"{}")
        for number, problem in (
            (2, ""),
            (3, "script.json: a: scene must be from 1 to 2, as in film.json, not 3"),
        ):
            self.load({"name": "a", "text": "A", "scene": number})
            found = [text for text in config.check_project(self.project) if text.startswith("script.json")]
            self.assertEqual(found, [problem] if problem else [])


if __name__ == "__main__":
    unittest.main()
