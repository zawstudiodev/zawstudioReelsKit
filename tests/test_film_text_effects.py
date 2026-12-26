import unittest
from collections.abc import Callable
from dataclasses import replace
from typing import Any, ClassVar

from reelskit.film.text_effects import Outline, Plate, Shadow
from reelskit.schema import SpecError
from reelskit.standards import MAX_OUTLINE, MAX_PLATE_PADDING, MAX_SHADOW_SHIFT
from support import film_spec, scene


class TextEffectTests(unittest.TestCase):
    def test_defaults_follow_the_size_of_the_text(self) -> None:
        for size, line, shift, reach in ((100, 5, 5, (35, 35)), (200, 10, 10, (70, 70)), (16, 1, 1, (6, 6))):
            with self.subTest(size=size):
                self.assertEqual(Outline().options(size), f":borderw={line}:bordercolor=0x000000@1")
                self.assertEqual(Shadow().options(size), f":shadowx={shift}:shadowy={shift}:shadowcolor=0x000000@0.6")
                self.assertEqual(Plate().reach(size), reach)

    def test_own_values_replace_the_defaults(self) -> None:
        self.assertEqual(
            Outline(color="#FF5A3C", width=12, opacity=0.25).options(100), ":borderw=12:bordercolor=0xFF5A3C@0.25"
        )
        self.assertEqual(
            Shadow(color="#FF5A3C", x=0, y=-8, opacity=1).options(100), ":shadowx=0:shadowy=-8:shadowcolor=0xFF5A3C@1"
        )
        self.assertEqual(
            Plate(color="#FF5A3C", padding=50, opacity=1).options(100, 172),
            ":box=1:boxcolor=0xFF5A3C@1:boxborderw=50|50:boxh=72",
        )

    def test_a_narrow_plate_still_has_room_for_accents_and_tails(self) -> None:
        self.assertEqual(Plate(padding=0).reach(100), (0, 25))
        self.assertEqual(Plate(padding=24).reach(100), (24, 25))
        self.assertEqual(Plate(padding=26).reach(100), (26, 26))

    def test_limits(self) -> None:
        colors = "opacity is {:g}, it must be above 0 and at most 1"
        fields: tuple[tuple[Callable[..., object], str, int, int], ...] = (
            (Outline, "width", 1, MAX_OUTLINE),
            (Shadow, "x", -MAX_SHADOW_SHIFT, MAX_SHADOW_SHIFT),
            (Shadow, "y", -MAX_SHADOW_SHIFT, MAX_SHADOW_SHIFT),
            (Plate, "padding", 0, MAX_PLATE_PADDING),
        )
        for effect, name, lowest, highest in fields:
            for value in (lowest, highest):
                self.assertEqual(getattr(effect(**{name: value}), name), value)
            for value in (lowest - 1, highest + 1):
                with self.subTest(field=name, value=value):
                    message = f"{name} is {value}, it must be from {lowest} to {highest} px"
                    with self.assertRaises(ValueError) as caught:
                        effect(**{name: value})
                    self.assertEqual(str(caught.exception), message)
        for effect in (Outline, Shadow, Plate):
            for opacity in (0, -0.1, 1.01, float("nan")):
                with self.subTest(effect=effect.__name__, opacity=opacity), self.assertRaises(ValueError) as caught:
                    effect(opacity=opacity)
                self.assertEqual(str(caught.exception), colors.format(opacity))
            with self.assertRaisesRegex(ValueError, "^invalid color: red$"):
                effect(color="red")

    def test_effects_grow_with_the_output_size(self) -> None:
        self.assertEqual(Outline(width=5).grown(2), Outline(width=10))
        self.assertEqual(Outline(width=1).grown(0.4), Outline(width=1))
        self.assertEqual(Shadow(x=-6, y=9, opacity=0.5).grown(2 / 3), Shadow(x=-4, y=6, opacity=0.5))
        self.assertEqual(Plate(padding=30).grown(2), Plate(padding=60))
        for effect in (Outline(), Shadow(), Plate()):
            self.assertEqual(effect.grown(2), effect)


class FilmFieldTests(unittest.TestCase):
    EFFECTS: ClassVar[dict[str, Any]] = {
        "outline": {"color": "#112233", "width": 3},
        "shadow": {"x": 4},
        "plate": {},
    }

    def test_a_scene_and_each_of_its_texts_can_have_all_three(self) -> None:
        first = {"text": "A"} | self.EFFECTS
        spec = film_spec(scenes=[scene(**self.EFFECTS), {"start": 2, "end": 4, "texts": [first, {"text": "B"}]}])
        shown = [(block.outline, block.shadow, block.plate) for block in spec.blocks.values()]
        effects = (Outline(color="#112233", width=3), Shadow(x=4), Plate())
        self.assertEqual(shown, [effects, effects, (None, None, None)])

    def test_effects_grow_with_the_whole_film(self) -> None:
        block = film_spec(scenes=[scene(**self.EFFECTS)]).scaled(2).scenes[0]
        self.assertEqual((block.outline, block.shadow), (Outline(color="#112233", width=6), Shadow(x=8)))

    def test_wrong_values_name_their_scene(self) -> None:
        cases: tuple[tuple[dict[str, Any], str], ...] = (
            ({"outline": {"color": "red"}}, "outline: invalid color: red"),
            ({"shadow": {"blur": 4}}, "shadow: unknown fields: blur"),
            ({"plate": True}, "plate must be an object"),
            ({"plate": {"padding": 201}}, "plate: padding is 201, it must be from 0 to 200 px"),
        )
        for changes, message in cases:
            with self.subTest(message), self.assertRaises(SpecError) as caught:
                film_spec(scenes=[scene(**changes)])
            self.assertEqual(caught.exception.problems, [f"film.json: scenes item 1: {message}"])
        with self.assertRaisesRegex(SpecError, "plate: not used with texts, each of the texts has its own"):
            film_spec(scenes=[scene(text="", texts=[{"text": "A"}], plate={})])

    def test_a_film_without_effects_stays_as_it_was(self) -> None:
        block = film_spec(scenes=[scene()]).scenes[0]
        self.assertEqual((block.outline, block.shadow, block.plate, block.reach), (None, None, None, (0, 0)))
        self.assertEqual(replace(block, plate=None).height, block.height)


if __name__ == "__main__":
    unittest.main()
