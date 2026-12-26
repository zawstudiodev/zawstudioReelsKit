import tempfile
import unittest
from itertools import product
from pathlib import Path
from typing import Any

from reelskit.film.contrast import contrast_notes, text_contrast
from reelskit.film.layout import TextBlock
from reelskit.film.spec import FilmSpec
from reelskit.film.text_effects import Outline, Plate, Shadow
from reelskit.standards import MIN_CONTRAST
from support import FONT, film_spec, scene, tiny_font, touch


class TextContrastTests(unittest.TestCase):
    def test_known_colors_have_the_contrast_of_wcag(self) -> None:
        for color, surface, expected in (
            ("#FFFFFF", "#000000", 21),
            ("#000000", "#FFFFFF", 21),
            ("#FFFFFF", "#FFFFFF", 1),
            ("#767676", "#FFFFFF", 4.54),
            ("#FF0000", "#FFFFFF", 4),
        ):
            with self.subTest(color=color, surface=surface):
                self.assertAlmostEqual(text_contrast(TextBlock(text="A", color=color), surface), expected, delta=0.005)

    def test_default_plate_makes_white_text_readable_on_every_color(self) -> None:
        levels = ("00", "80", "FF")
        for surface in ("#" + "".join(parts) for parts in product(levels, repeat=3)):
            with self.subTest(surface):
                self.assertGreaterEqual(text_contrast(TextBlock(text="A", plate=Plate()), surface), MIN_CONTRAST)

    def test_outline_and_plate_count_and_the_shadow_does_not(self) -> None:
        for effects, expected in (
            ({"outline": Outline()}, 21),
            ({"outline": Outline(color="#FFFFFF")}, 1),
            ({"plate": Plate(opacity=1)}, 21),
            ({"plate": Plate(color="#FFFFFF", opacity=1), "outline": Outline()}, 21),
            ({"shadow": Shadow(opacity=1)}, 1),
        ):
            with self.subTest(effects):
                block = TextBlock(text="A", **effects)
                self.assertAlmostEqual(text_contrast(block, "#FFFFFF"), expected)


class ContrastNoteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        touch(self.root / FONT, tiny_font("AB", (500, 500, 500)))

    def notes(self, *scenes: dict[str, Any], **changes: Any) -> list[str]:
        spec: FilmSpec = film_spec(scenes=list(scenes), **changes)
        return contrast_notes(spec, self.root)

    def test_a_weak_text_is_named_with_advice(self) -> None:
        texts = [{"text": "A"}, {"text": "B", "color": "#111111", "y": 300}]
        self.assertEqual(
            self.notes(scene(text="", texts=texts), scene(color="#222222")),
            [
                'scene 1, text 2: the text has a contrast of 1.0:1 and needs 3:1, add "plate": {} or change its color',
                'scene 2: the text has a contrast of 1.2:1 and needs 3:1, add "plate": {} or change its color',
            ],
        )

    def test_a_weak_plate_gets_other_advice(self) -> None:
        plate = {"color": "#FFFFFF", "opacity": 0.9}
        self.assertEqual(
            self.notes(scene(plate=plate)),
            ["scene 1: the text has a contrast of 1.2:1 and needs 3:1, change the color or opacity of its plate"],
        )

    def test_smaller_text_needs_more_contrast(self) -> None:
        gray = {"color": "#808080", "text": "A"}
        self.assertEqual(self.notes(scene(size=72, **gray), background="#FFFFFF"), [])
        self.assertEqual(
            self.notes(scene(size=71, **gray), background="#FFFFFF"),
            ['scene 1: the text has a contrast of 3.9:1 and needs 4.5:1, add "plate": {} or change its color'],
        )

    def test_a_box_behind_the_whole_text_is_the_background(self) -> None:
        white = {"x": 0, "y": 800, "w": 1080, "h": 300, "color": "#FFFFFF"}
        dark = {"color": "#000000", "y": 900}
        self.assertEqual(len(self.notes(scene(y=900, boxes=[white]))), 1)
        self.assertEqual(self.notes(scene(boxes=[white], **dark)), [])
        self.assertEqual(len(self.notes(scene(boxes=[white, white | {"color": "#111111"}], **dark))), 1)

    def test_unknown_backgrounds_give_no_note(self) -> None:
        weak = {"color": "#000000", "y": 900}
        edge = {"x": 0, "y": 950, "w": 1080, "h": 300, "color": "#FFFFFF"}
        whole = edge | {"y": 0, "h": 1920}
        for name, scenes in {
            "box across the text": [scene(boxes=[edge], **weak)],
            "box of another scene": [scene(boxes=[whole], text="B", y=100, color="#101010"), scene(**weak)],
            "clip": [scene(clip={"file": "a.mp4"}, **weak)],
            "clip of another scene": [scene(**weak), scene(start=1, end=3, clip={"file": "a.mp4"}, text="")],
        }.items():
            with self.subTest(name):
                self.assertEqual(self.notes(*scenes), [])
        later = scene(start=2, end=4, clip={"file": "a.mp4"}, text="")
        self.assertEqual(len(self.notes(scene(**weak), later)), 1)


if __name__ == "__main__":
    unittest.main()
