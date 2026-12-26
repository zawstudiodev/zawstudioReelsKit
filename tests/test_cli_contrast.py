from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.cli.app import main
from reelskit.delivery.contrast import Reading, Text
from reelskit.film.providers import FfmpegProvider
from support import scene, tiny_font, touch

PROJECT = Path("reel")
PLATE = "box behind it with `boxes`"
DARK = Reading(1, 21, (255, 255, 255), (0, 0, 0), 1, 0, 0)
LIGHT = Reading(2.5, 1.19, (255, 255, 255), (235, 235, 235), 1, 0.82, 0.83)
MIXED = Reading(3, 2.999, (255, 255, 255), (148, 148, 148), 1, 0, 0.9)


class ContrastCommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.output = self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.errors = self.enterContext(contextlib.redirect_stderr(io.StringIO()))
        self.enterContext(mock.patch.object(FfmpegProvider, "available", return_value=True))
        self.measure = self.enterContext(mock.patch("reelskit.film.contrast.measure_texts", return_value=([], [])))
        touch(Path("main.ttf"), tiny_font("A"))
        self.write("reel", slug="reel", format="9:16", fps=60, resolution="auto", duration_s=4, elements=[])
        self.write("film", **self.film())

    def write(self, name: str, **content: Any) -> None:
        touch(PROJECT / "data" / f"{name}.json", json.dumps(content).encode())

    def film(self) -> dict[str, Any]:
        size = [1080, 1920]
        scenes = [scene(size=90, y=900)]
        return {"duration_s": 4, "size": size, "background": "#000000", "font": "main.ttf", "scenes": scenes}

    def run_with(self, *readings: Reading, unseen: tuple[str, ...] = (), options: tuple[str, ...] = ()) -> int:
        texts = [Text(f"scene {number}", "Order today", 3, PLATE, (one,)) for number, one in enumerate(readings, 1)]
        self.measure.return_value = (texts, list(unseen))
        return main(["contrast", str(PROJECT), *options])

    def test_text_below_its_limit_fails_with_its_scene_time_and_advice(self) -> None:
        self.assertEqual(self.run_with(DARK, LIGHT, MIXED), 1)
        self.assertEqual(
            self.errors.getvalue().splitlines(),
            [
                '[FAIL] low contrast at 2.5 s in scene 2 "Order today": 1.1:1, it needs 3:1. '
                "Put a dark box behind it with `boxes` or use the color #000000 (17.4:1)",
                '[FAIL] low contrast at 3 s in scene 3 "Order today": 2.9:1, it needs 3:1. '
                "Put a dark box behind it with `boxes`",
            ],
        )
        self.assertRegex(self.output.getvalue(), r'scene 1 "Order today" +21:1 +3:1 +1 s +#FFFFFF +#000000')

    def test_good_film_passes(self) -> None:
        self.assertEqual(self.run_with(DARK), 0)
        self.assertIn("[OK] every text has enough contrast: 4.5:1, or 3:1 for large text", self.output.getvalue())

    def test_json_has_the_values_of_every_text(self) -> None:
        self.assertEqual(self.run_with(DARK, LIGHT, unseen=('scene 3 "A"',), options=("--json",)), 1)
        data = json.loads(self.output.getvalue())["data"]
        self.assertEqual(data["not_measured"], ['scene 3 "A"'])
        self.assertEqual([text["better_color"] for text in data["texts"]], [None, "#000000"])
        self.assertEqual(
            data["texts"][1],
            {
                "scene": "scene 2",
                "text": "Order today",
                "at_s": 2.5,
                "contrast": 1.19,
                "needed": 3,
                "passes": False,
                "letters": "#FFFFFF",
                "background": "#EBEBEB",
                "better_color": "#000000",
            },
        )

    def test_film_without_a_measured_text_is_no_success_message(self) -> None:
        self.assertEqual(self.run_with(unseen=('scene 1 "A"',)), 0)
        self.assertIn("The film has no text that can be measured", self.output.getvalue())
        self.assertNotIn("[OK]", self.output.getvalue())
        self.assertIn('too small: scene 1 "A"', self.errors.getvalue() + self.output.getvalue())

    def test_film_is_measured_at_the_frame_rate_of_the_render(self) -> None:
        self.assertEqual(self.run_with(DARK), 0)
        self.assertEqual(self.measure.call_args.args[0].fps, 60)

    def test_broken_film_is_refused_before_the_measurement(self) -> None:
        self.write("film", **self.film() | {"font": "none.ttf"})
        self.assertEqual(self.run_with(DARK), 2)
        self.measure.assert_not_called()
        self.assertIn("missing font file: none.ttf", self.errors.getvalue())


if __name__ == "__main__":
    unittest.main()
