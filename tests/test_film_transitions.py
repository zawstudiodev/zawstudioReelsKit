import unittest
from typing import Any

from reelskit.film import transitions
from reelskit.film.ffmpeg import build_filter_graph
from reelskit.film.scene import TRANSITIONS, Scene, Transition
from reelskit.standards import FRAME_RATES
from support import film_spec, scene


def scenes(kind: str = "fade") -> list[dict[str, object]]:
    change = {"type": kind, "length": 0.5}
    return [scene(start=0, end=2), scene(start=2, end=4, transition=change)]


class TransitionTests(unittest.TestCase):
    def test_every_kind_has_an_xfade_at_the_start_of_its_scene(self) -> None:
        self.assertEqual(set(transitions.XFADE), set(TRANSITIONS))
        for kind in TRANSITIONS:
            for fps in FRAME_RATES:
                with self.subTest(kind=kind, fps=fps):
                    graph = build_filter_graph(film_spec(duration_s=4, fps=fps, scenes=scenes(kind)))
                    mix = f"xfade=transition={transitions.XFADE[kind]}:duration="
                    self.assertIn(mix, graph)
                    self.assertIn(":offset=2.000000", graph)
                    self.assertIn(f"trim=start_frame={2 * fps},setpts=PTS-STARTPTS", graph)

    def test_old_scene_stays_under_the_change(self) -> None:
        graph = build_filter_graph(film_spec(duration_s=4, fps=30, scenes=scenes()))
        self.assertIn(r"gte(n\,0)*lt(n\,75)", graph)
        self.assertIn(r"gte(n\,60)*lt(n\,120)", graph)

    def test_films_without_a_transition_have_one_canvas(self) -> None:
        graph = build_filter_graph(film_spec(duration_s=4, scenes=[scene(start=0, end=4)]))
        self.assertNotIn("xfade", graph)
        self.assertNotIn("alpha=clip((4", graph)
        self.assertEqual(graph.count("color=c="), 1)

    def test_text_fades_out_at_the_end_of_its_scene(self) -> None:
        graph = build_filter_graph(film_spec(duration_s=4, scenes=[scene(start=0, end=4, fade_out_s=1, fade_s=0)]))
        self.assertIn(r":alpha=clip((4-t)/1\,0\,1)", graph)
        both = build_filter_graph(film_spec(duration_s=4, scenes=[scene(start=0, end=4, fade_out_s=1)]))
        self.assertIn(r":alpha=min(clip((t-0)/0.4\,0\,1)\,clip((4-t)/1\,0\,1))", both)

    def test_wrong_values_are_refused(self) -> None:
        for values in ({"type": "spin"}, {"type": "fade", "length": 0}, {"type": "fade", "length": 3}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                Transition(**values)
        refused: list[dict[str, Any]] = [
            {"fade_out_s": 3},
            {"fade_out_s": -1},
            {"transition": Transition("fade", 1.5)},
        ]
        for values in refused:
            with self.subTest(values=values), self.assertRaises(ValueError):
                Scene(start=0, end=1, text="A", **values)

    def test_a_scene_that_crosses_a_change_is_named(self) -> None:
        kept = Scene(start=0, end=4, text="A")
        late = Scene(start=2, end=4, text="B", transition=Transition("fade"))
        found = transitions.problems([kept, late])
        self.assertEqual(len(found), 1)
        self.assertIn("end scene 1 at 2 s", found[0])
        self.assertEqual(transitions.problems([Scene(start=0, end=2, text="A"), late]), [])
