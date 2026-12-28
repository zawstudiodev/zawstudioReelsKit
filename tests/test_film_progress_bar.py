import tempfile
import unittest
from pathlib import Path
from typing import Any

from reelskit.delivery.profiles import PLATFORMS
from reelskit.film.ffmpeg import build_filter_graph
from reelskit.film.spec import FilmSpec
from reelskit.film.validation import validate_film
from reelskit.schema import SpecError
from reelskit.standards import PROGRESS_GAP_PX


def film(progress: dict[str, Any], **scene: Any) -> dict[str, Any]:
    scenes = [{"start": i * 2, "end": i * 2 + 2, "text": f"Item {i}"} | scene for i in range(5)]
    values = {"duration_s": 10, "size": [1080, 1920], "background": "#000000", "font": "f.ttf"}
    return values | {"scenes": scenes, "progress": progress}


def spec(progress: dict[str, Any], **scene: Any) -> FilmSpec:
    return FilmSpec.from_dict(film(progress, **scene))


def problems(value: FilmSpec) -> list[str]:
    with tempfile.TemporaryDirectory() as folder:
        found = validate_film(value, Path(folder))
    return [problem for problem in found if "progress" in problem]


class CountingTests(unittest.TestCase):
    def test_the_intro_and_the_ending_are_left_out(self) -> None:
        value = spec({"skip_first": 1, "skip_last": 1})
        assert value.progress
        self.assertEqual([step.start for step in value.progress.steps(value.scenes)], [2, 4, 6])

    def test_the_counter_names_every_step(self) -> None:
        graph = build_filter_graph(spec({"style": "counter", "skip_first": 1, "skip_last": 1}))
        for text in ("text=1/3", "text=2/3", "text=3/3"):
            self.assertIn(text, graph)

    def test_a_longer_scene_moves_the_bar_without_an_edit(self) -> None:
        data = film({"skip_last": 1})
        data["scenes"][3]["end"] = 9
        data["scenes"][4] |= {"start": 9}
        self.assertIn("lt(n\\,270)", build_filter_graph(FilmSpec.from_dict(data)))

    def test_segments_have_one_moving_part_each(self) -> None:
        graph = build_filter_graph(spec({"style": "segments"}))
        self.assertEqual(graph.count("overlay="), 5)
        self.assertEqual(graph.count("color=c=0xFFFFFF:s="), 5)

    def test_a_skip_of_every_scene_is_a_problem(self) -> None:
        self.assertEqual(
            problems(spec({"skip_first": 3, "skip_last": 2})),
            ["progress: skip_first and skip_last leave none of the 5 scenes to count"],
        )

    def test_an_unknown_style_is_refused(self) -> None:
        with self.assertRaisesRegex(SpecError, "unknown progress style 'ring'"):
            spec({"style": "ring"})


class PlaceTests(unittest.TestCase):
    def test_it_stands_below_the_covered_top_between_the_sides(self) -> None:
        value = spec({})
        assert value.progress and value.progress.y is not None and value.progress.width is not None
        zones = PLATFORMS["all"].zones_for(value.ratio)
        self.assertEqual(value.progress.y, zones.top + PROGRESS_GAP_PX)
        self.assertEqual(value.progress.width, 1080 - 2 * max(zones.left, zones.right))

    def test_a_text_at_the_top_starts_below_it(self) -> None:
        value = spec({}, place="top")
        assert value.progress and value.progress.y is not None
        self.assertGreater(value.scenes[0].top, value.progress.y + value.progress.height)
        self.assertEqual(problems(value), [])

    def test_a_text_under_it_is_refused(self) -> None:
        found = problems(spec({}, y=300))
        self.assertEqual(len(found), 5)
        self.assertIn("scene 1: the text is under the progress, move it to y ", found[0])

    def test_it_grows_with_the_output(self) -> None:
        small, large = spec({}).progress, spec({}).scaled(2).progress
        assert small and large and small.y and small.width
        self.assertEqual((large.y, large.width), (2 * small.y, 2 * small.width))


if __name__ == "__main__":
    unittest.main()
