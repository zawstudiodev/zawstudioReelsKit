import contextlib
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any, cast

from reelskit.motion import safe_area
from reelskit.motion.spec import MotionSpec
from reelskit.project import config, readability
from reelskit.project.readability import ShownText
from reelskit.standards import MIN_VIEW_TEXT_SIZE, TEXT_STEP_S
from support import FONT, scene, touch


class Camera:
    def __init__(self, at: Any) -> None:
        self.at = at

    def ask(self, time: float, script: str, argument: Any = None) -> Any:
        boxes = [
            {"element": name, "text": text, "left": 0, "top": 0, "right": 1, "bottom": 1, "size": 40, "fine": fine}
            for name, text, fine in self.at(time)
        ]
        return {"boxes": boxes, "unread": False}


class ReadabilityTests(unittest.TestCase):
    def test_small_text_and_short_time_are_named_with_the_fix(self) -> None:
        found = readability.problems([ShownText("scene 3", "x" * 62, 30, 1.8)], (1080, 1920))
        self.assertEqual(MIN_VIEW_TEXT_SIZE, 34)
        self.assertEqual(
            found,
            [
                "scene 3: text of 30 px is too small to read on a phone, use at least 34 px",
                "scene 3: 62 characters in 1.8 s, needs about 3.1 s",
            ],
        )

    def test_polish_text_needs_more_time_and_size_follows_the_frame(self) -> None:
        found = readability.problems([ShownText("scene 1", "ą" * 34, 60, 1.8)], (2160, 3840))
        self.assertEqual(
            found,
            [
                "scene 1: text of 60 px is too small to read on a phone, use at least 68 px",
                "scene 1: 34 characters in 1.8 s, needs about 2.0 s",
            ],
        )

    def test_an_animated_text_gets_one_message_about_its_time(self) -> None:
        scenes = [
            scene(start=0, end=4, text="a long line of words that is typed here", enter="typewriter", enter_s=3.5),
            scene(start=4, end=5, text="Go", enter="pop", enter_s=0.8),
            scene(start=5, end=6, text="Terms apply to all", enter="pop", enter_s=0.9, fine_print=True),
        ]
        film = {"duration_s": 6, "size": [1080, 1920], "background": "#000000", "font": FONT, "scenes": scenes}
        with tempfile.TemporaryDirectory() as folder, contextlib.chdir(folder):
            Path("reel/data").mkdir(parents=True)
            touch(Path(FONT))
            Path("reel/data/film.json").write_text(json.dumps(film), encoding="utf-8")
            notes = [note for note in config.warnings(Path("reel")) if " s, " in note]
        self.assertEqual(len(notes), 2, notes)
        self.assertIn("scene 1: 39 characters in 0.5 s, needs about 1.9 s", notes[0] + notes[1])
        self.assertIn("scene 2: the whole text is on screen for 0.2 s", notes[0] + notes[1])

    def test_typed_text_counts_once_and_fine_print_is_left_out(self) -> None:
        def page(time: float) -> list[tuple[str, str, bool]]:
            typed = ("typed", "abcdefghij"[: int(time * 10) + 1], False)
            return [typed, ("legal", "Terms apply", True)] + ([("title", "Hello", False)] if time < 1 else [])

        spec = MotionSpec(page="film/index.html", duration=2)
        texts = safe_area.shown_texts(spec, cast(Any, Camera(page)))
        texts.sort(key=lambda text: text.text, reverse=True)
        self.assertEqual([text.text for text in texts], ["abcdefghij", "Hello"])
        self.assertAlmostEqual(texts[0].shown_s or 0, 2)
        self.assertAlmostEqual(texts[1].shown_s or 0, 1, delta=TEXT_STEP_S)

    def test_counting_number_is_read_only_where_it_stops(self) -> None:
        def page(time: float) -> list[tuple[str, str, bool]]:
            value = min(int(time * 2000), 1250)
            return [("counter", f"{value:,}+", False), ("price", f"{min(int(time * 10), 9)} zł of 9", False)]

        spec = MotionSpec(page="film/index.html", duration=2)
        texts = safe_area.shown_texts(spec, cast(Any, Camera(page)))
        self.assertEqual(sorted(text.text.split(" at ")[0] for text in texts), ["1,250+", "9 zł of 9"])
        self.assertEqual(readability.problems(texts, (1080, 1920)), [])

    def test_number_that_never_stops_is_reported(self) -> None:
        def page(time: float) -> list[tuple[str, str, bool]]:
            return [("clock", f"{round(time * 1000):06} ms", False)]

        spec = MotionSpec(page="film/index.html", duration=2)
        found = readability.problems(safe_area.shown_texts(spec, cast(Any, Camera(page))), (1080, 1920))
        self.assertEqual(len(found), 1, found)


if __name__ == "__main__":
    unittest.main()
