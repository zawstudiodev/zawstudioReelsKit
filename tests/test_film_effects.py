import tempfile
import unittest
from pathlib import Path
from typing import Any

from reelskit.delivery.profiles import PLATFORMS
from reelskit.film.effects import Outline, Plate, Shadow
from reelskit.film.ffmpeg import build_filter_graph
from reelskit.film.spec import FilmSpec
from reelskit.film.validation import contrast_notes, validate_film
from reelskit.schema import SpecError
from reelskit.standards import MAX_OUTLINE_PX, MAX_PLATE_PADDING_PX, MAX_SHADOW_PX, SAFE_MARGIN

ALL: dict[str, Any] = {"outline": {}, "shadow": {}, "plate": {}}


def film(background: str = "#000000", **scene: Any) -> dict[str, Any]:
    values = {"start": 0, "end": 4, "text": "Free shipping", "size": 90} | scene
    return {"duration_s": 4, "size": [1080, 1920], "background": background, "font": "f.ttf", "scenes": [values]}


def spec(background: str = "#000000", **scene: Any) -> FilmSpec:
    return FilmSpec.from_dict(film(background, **scene))


class LimitTests(unittest.TestCase):
    def test_values_outside_the_limits_are_refused(self) -> None:
        cases: tuple[tuple[type[Outline] | type[Shadow] | type[Plate], dict[str, Any]], ...] = (
            (Outline, {"width": MAX_OUTLINE_PX + 1}),
            (Outline, {"width": 0}),
            (Outline, {"opacity": 0}),
            (Shadow, {"x": MAX_SHADOW_PX + 1}),
            (Shadow, {"color": "red"}),
            (Plate, {"padding": MAX_PLATE_PADDING_PX + 1}),
            (Plate, {"opacity": 1.5}),
        )
        for effect, values in cases:
            with self.subTest(effect=effect.__name__, values=values), self.assertRaises(ValueError):
                effect(**values)

    def test_a_scene_with_texts_has_the_effects_on_each_text(self) -> None:
        with self.assertRaisesRegex(SpecError, "plate: not used with texts"):
            spec(text="", texts=[{"text": "A"}], plate={})


class DrawingTests(unittest.TestCase):
    def test_the_three_effects_work_together(self) -> None:
        graph = build_filter_graph(spec(**ALL))
        for option in ("borderw=4", "bordercolor=0x000000@1", "shadowx=4", "shadowcolor=0x000000@0.6", "box=1"):
            self.assertIn(option, graph)
        self.assertLess(graph.index("box=1"), graph.index("borderw=4"))

    def test_the_plates_of_two_lines_touch_without_adding_up(self) -> None:
        graph = build_filter_graph(spec(text="One\nTwo", size=100, plate={"padding": 30}))
        self.assertIn("boxborderw=30|30|0|30:boxh=120", graph)
        self.assertIn("boxborderw=0|30|30|30:boxh=120", graph)

    def test_the_effects_grow_with_the_output(self) -> None:
        block = spec(**ALL).scaled(2).scenes[0]
        assert block.outline and block.shadow and block.plate
        self.assertEqual((block.outline.width, block.shadow.x, block.plate.padding), (8, 8, 48))


class PlaceTests(unittest.TestCase):
    def test_the_plate_starts_at_the_margin(self) -> None:
        for align in ("left", "right"):
            block = spec(align=align, plate={"padding": 40}).scenes[0]
            width = 500
            left = block.left(width) - block.reach
            self.assertGreaterEqual(left, SAFE_MARGIN)
            self.assertLessEqual(left + width + 2 * block.reach, 1080 - SAFE_MARGIN)

    def test_a_named_place_keeps_the_plate_between_the_covered_zones(self) -> None:
        zones = PLATFORMS["all"].zones_for(spec().ratio)
        top = spec(place="top", plate={"padding": 40}).scenes[0]
        low = spec(place="lower-third", plate={"padding": 40}).scenes[0]
        self.assertEqual(top.top - top.reach, zones.top)
        self.assertEqual(low.top + low.height + low.reach, 1920 - zones.bottom)

    def test_fit_leaves_room_for_the_plate(self) -> None:
        long = "A title that has to shrink"
        plain = spec(text=long, fit=True).scenes[0]
        plated = spec(text=long, fit=True, plate={"padding": 80}).scenes[0]
        self.assertLess(plated.size, plain.size)

    def test_the_checks_count_the_plate(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            problems = validate_film(spec(y=0, plate={}), Path(folder))
        self.assertIn("scene 1: y is 0, it must be from 24 to 1788 px to keep the whole text in the frame", problems)


class ContrastTests(unittest.TestCase):
    def notes(self, background: str, **scene: Any) -> list[str]:
        with tempfile.TemporaryDirectory() as folder:
            return contrast_notes(spec(background, **scene), Path(folder))

    def test_light_text_on_white_needs_a_plate(self) -> None:
        [note] = self.notes("#FFFFFF")
        self.assertIn('add a plate behind it, such as "plate": {"color": "#000000"}', note)

    def test_the_default_plate_makes_white_text_readable_on_white_and_black(self) -> None:
        self.assertEqual(self.notes("#FFFFFF", plate={}), [])
        self.assertEqual(self.notes("#000000", plate={}), [])

    def test_a_dark_outline_is_enough(self) -> None:
        self.assertEqual(self.notes("#FFFFFF", outline={}), [])

    def test_a_weak_plate_is_named(self) -> None:
        [note] = self.notes("#FFFFFF", plate={"opacity": 0.1})
        self.assertIn("make its plate more opaque", note)

    def test_a_box_behind_the_text_counts(self) -> None:
        box = {"x": 0, "y": 0, "w": 1080, "h": 1920, "color": "#000000"}
        self.assertEqual(self.notes("#FFFFFF", boxes=[box]), [])
        self.assertEqual(len(self.notes("#000000", boxes=[box | {"color": "#FFFFFF"}])), 1)


if __name__ == "__main__":
    unittest.main()
