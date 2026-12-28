"""Gradients, pictures and clips behind the texts of a text film."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Any

from reelskit.film.background import Background
from reelskit.film.ffmpeg import build_filter_graph
from reelskit.film.validation import contrast_notes
from reelskit.project.json_schema import build_schema
from support import film_spec, scene, tiny_font, touch

GRADIENT = {"gradient": ["#000000", "#203080"]}


class BackgroundTests(unittest.TestCase):
    def test_a_color_is_read_as_before(self) -> None:
        spec = film_spec(background="#101010")
        self.assertEqual(spec.backgrounds, {})
        self.assertIn("color=c=0x101010:", build_filter_graph(spec))

    def test_every_kind_is_painted_for_the_film_and_for_a_scene(self) -> None:
        scenes = [
            scene(start=0, end=2, background={"picture": "a.png", "move": True, "dim": 0.4}),
            scene(start=2, end=4, background="#102030"),
        ]
        spec = film_spec(background=GRADIENT, scenes=scenes)
        graph = build_filter_graph(spec)
        self.assertIn("gradients=s=1080x1920", graph)
        self.assertIn("movie=bg0.png", graph)
        self.assertIn("force_original_aspect_ratio=increase", graph)
        self.assertIn("perspective=", graph)
        self.assertIn("color=black@0.4", graph)
        self.assertIn(r"enable=gte(n\,60)*lt(n\,120):color=0x102030", graph)
        self.assertLess(graph.index("[back0_0]overlay"), graph.index("drawtext"))
        self.assertEqual(spec.recordings, ["a.png"])

    def test_wrong_backgrounds_are_refused(self) -> None:
        refused: list[dict[str, Any]] = [
            {},
            {"picture": "a.png", "clip": "b.mp4"},
            {"clip": "b.mp4", "move": True},
            {"picture": "a.png", "from_s": 1},
            {"picture": "a.png", "dim": 2},
            {"gradient": ("#000000", "blue")},
        ]
        for values in refused:
            with self.subTest(values=values), self.assertRaises(ValueError):
                Background(**values)

    def test_contrast_counts_both_colors_of_a_gradient(self) -> None:
        spec = film_spec(background={"gradient": ["#000000", "#FFFFFF"]})
        with tempfile.TemporaryDirectory() as folder:
            touch(Path(folder) / spec.font, tiny_font("abcdefghijklmnopqrstuvwxyz "))
            self.assertTrue(contrast_notes(spec, Path(folder)))

    def test_the_schema_allows_a_text_or_an_object(self) -> None:
        schema = build_schema("film.json")
        choices = schema["properties"]["background"]["anyOf"]
        self.assertEqual(choices[0]["type"], "string")
        self.assertIn("Background", schema["definitions"])


if __name__ == "__main__":
    unittest.main()
