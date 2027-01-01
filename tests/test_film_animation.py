"""How the texts of a text film appear and leave."""

from __future__ import annotations

import unittest
from typing import Any

from reelskit.film import animation
from reelskit.film.ffmpeg import build_filter_graph
from reelskit.film.scene import Scene
from reelskit.film.validation import reading_notes
from reelskit.standards import ANIMATIONS
from support import film_spec, scene


def text(**values: Any) -> Scene:
    base: dict[str, Any] = {"start": 0, "end": 4, "text": "one two\nsix"}
    return Scene(**base | values)


class AnimationTests(unittest.TestCase):
    def test_every_animation_draws_every_line(self) -> None:
        for kind in ANIMATIONS:
            with self.subTest(kind=kind):
                spec = film_spec(duration_s=4, scenes=[scene(start=0, end=4, text="a b\nc", enter=kind, exit=kind)])
                graph = build_filter_graph(spec)
                self.assertIn("textfile=scene0_line0.txt", graph)
                self.assertIn("textfile=scene0_line1.txt", graph)
                self.assertNotIn("fontsize=96*", graph)

    def test_typed_text_grows_line_by_line(self) -> None:
        first, second = animation.pieces(text(enter="typewriter", enter_s=0.9), 30)
        self.assertEqual([piece.end for piece in first], [1, 2, 3, 5, 6, None])
        self.assertEqual([piece.end for piece in second], [1, 2, None])
        self.assertTrue(first[0].enable.startswith(r"gte(n\,3)"), first[0].enable)
        self.assertEqual(second[-1].enable, r"gte(n\,27)*lt(n\,120)")

    def test_words_are_erased_from_the_last_one(self) -> None:
        first, second = animation.pieces(text(exit="words", exit_s=0.9), 30)
        self.assertEqual(first[0].enable, r"gte(n\,0)*lt(n\,102)")
        self.assertEqual(second[0].enable, r"gte(n\,0)*lt(n\,93)")

    def test_pop_draws_each_size_with_its_own_filter(self) -> None:
        line, _ = animation.pieces(text(enter="pop", size=100), 30)
        sizes = [piece.size for piece in line]
        self.assertEqual(sizes[0], 60)
        self.assertGreater(len(set(sizes)), 3)
        self.assertIn(100, sizes)

    def test_slide_up_moves_the_text_by_an_expression_of_the_time(self) -> None:
        self.assertIn(r"+96*pow(1-clip((t-0)/0.4\,0\,1)\,2)", animation.top(text(enter="slide-up"), 30, 800, 96))

    def test_a_short_reading_time_is_named(self) -> None:
        short = scene(start=0, end=2, text="a long line of words that is typed", enter="typewriter")
        spec = film_spec(duration_s=2, scenes=[short])
        self.assertIn("it needs 1 s", reading_notes(spec)[0])
        self.assertEqual(reading_notes(film_spec(duration_s=2, scenes=[scene(start=0, end=1.4)])), [])

    def test_the_default_fade_counts_too(self) -> None:
        spec = film_spec(duration_s=2, scenes=[scene(start=0, end=1)])
        self.assertIn("on screen for 0.6 s", reading_notes(spec)[0])
        self.assertEqual(reading_notes(film_spec(duration_s=2, scenes=[scene(start=0, end=1, fine_print=True)])), [])

    def test_a_right_to_left_line_is_typed_from_its_right_edge(self) -> None:
        hebrew = scene(start=0, end=4, text="\u05e9\u05dc\u05d5\u05dd", enter="typewriter")
        self.assertIn("-text_w:", build_filter_graph(film_spec(duration_s=4, scenes=[hebrew])))
        self.assertTrue(animation.typed_from_right('"\u0645\u0631" 3'))
        self.assertFalse(animation.typed_from_right("3 ... "))

    def test_an_own_fade_time_that_leaves_too_little_time_is_named(self) -> None:
        for values in ({"fade_s": 0.8}, {"fade_out_s": 0.5}):
            with self.subTest(values=values):
                spec = film_spec(duration_s=1.2, scenes=[scene(start=0, end=1.2, **values)])
                self.assertIn("it needs 1 s", reading_notes(spec)[0])

    def test_wrong_values_are_refused(self) -> None:
        for values in ({"enter": "spin"}, {"exit": "spin"}, {"enter_s": 0}, {"exit_s": 11}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                text(**values)


if __name__ == "__main__":
    unittest.main()
