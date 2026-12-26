import contextlib
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.delivery.text_frame import ShownText
from reelskit.film.providers import FfmpegProvider
from reelskit.film.spec import FilmSpec
from reelskit.film.text_frames import shown_texts, text_frames
from reelskit.project.captions import Caption, save
from reelskit.standards import KERNING_RESERVE, LAYOUT_SIZE, SAFE_MARGIN
from support import FONT, film_spec, scene, tiny_font, touch

CAPTIONS = "reel/data/captions.json"
LETTERS = " ABCdehinorst"
WIDTHS = [500] * (len(LETTERS) + 1)


class TextFrameTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(contextlib.chdir(self.root))
        touch(self.root / FONT, tiny_font(LETTERS, WIDTHS))
        touch(self.root / CAPTIONS)
        touch(self.root / "fonts/Bold.ttf", tiny_font(LETTERS, WIDTHS, weight=700))


class ShownTextsTests(TextFrameTestCase):
    def names(self, spec: FilmSpec, *frames: int) -> list[list[str]]:
        return [[text.name for text in texts] for texts in shown_texts(spec, self.root, frames)]

    def test_text_has_its_place_its_size_and_its_weight(self) -> None:
        small = {"text": "A", "size": 40, "y": 1000, "font": "fonts/Bold.ttf", "align": "left"}
        spec = film_spec(scenes=[{"start": 0, "end": 2, "texts": [{"text": "AB\nABC", "size": 100, "y": 800}, small]}])
        first, second = shown_texts(spec, self.root, [30])[0]
        widest_line = (1.5 * 100) * KERNING_RESERVE
        left, right = (LAYOUT_SIZE[0] - widest_line) / 2, (LAYOUT_SIZE[0] + widest_line) / 2
        self.assertEqual(first, ShownText("AB\nABC", left, 800, right, 1020, 100, name="scene 1, text 1"))
        self.assertEqual((second.left, second.top, second.size, second.bold), (SAFE_MARGIN, 1000, 40, True))

    def test_only_texts_of_this_frame_are_shown(self) -> None:
        save(self.root / CAPTIONS, [Caption(1, 2, "third")])
        scenes = [scene(end=1, fade_s=0), scene(start=1, end=3, text="B", y=1500, fade_s=0)]
        spec = film_spec(scenes=scenes, captions={"file": CAPTIONS})
        shown = [["scene 1"], *[["scene 2", "caption 1 'third'"]] * 2, ["scene 2"], []]
        self.assertEqual(self.names(spec, 29, 30, 59, 60, 90), shown)

    def test_text_is_left_out_while_it_is_nearly_clear(self) -> None:
        spec = film_spec(scenes=[scene(fade_s=1)])
        self.assertEqual(self.names(spec, 0, 2, 3, 30), [[], [], ["scene 1"], ["scene 1"]])

    def test_page_of_a_composition_names_no_texts(self) -> None:
        spec = film_spec(scenes=[], composition="page.html", provider="hyperframes")
        self.assertEqual(self.names(spec, 0, 30), [[], []])


class DrawingTests(TextFrameTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.enterContext(mock.patch.object(FfmpegProvider, "available", return_value=True))

    def draw(self, spec: FilmSpec, frames: Sequence[int]) -> tuple[mock.Mock, list[Any]]:
        def stills(_: FilmSpec, __: Path, numbers: Sequence[int], folder: Path) -> list[Path]:
            return [folder / f"{number}.png" for number in numbers]

        with mock.patch.object(FfmpegProvider, "stills", side_effect=stills) as job:
            return job, text_frames(spec, self.root, frames, self.root / "frames")

    def test_every_text_gets_the_color_of_the_letters(self) -> None:
        save(self.root / CAPTIONS, [Caption(1, 2, "third")])
        texts = [{"text": "A", "color": "#FF0000"}, {"text": "B", "y": 1200}]
        spec = film_spec(
            scenes=[scene(color="#00FF00"), {"start": 2, "end": 4, "texts": texts}],
            captions={"file": CAPTIONS, "color": "#0000FF"},
        )
        job, frames = self.draw(spec, [45, 75, 45])
        for call, color in zip(job.call_args_list, (None, "#000000", "#FFFFFF"), strict=True):
            drawn, _, numbers, _ = call.args
            assert drawn.captions is not None
            colors = {block.color for block in drawn.blocks.values()} | {drawn.captions.color}
            self.assertEqual(colors, {color} if color else {"#FF0000", "#00FF00", "#0000FF", "#FFFFFF"})
            self.assertEqual(numbers, [45, 75])
        self.assertEqual([frame.picture.name for frame in frames], ["45.png", "75.png", "45.png"])
        self.assertEqual([frame.dark.parent.name for frame in frames], ["000000"] * 3)
        self.assertEqual([len(frame.texts) for frame in frames], [2, 2, 2])

    def test_frames_without_a_text_are_drawn_once(self) -> None:
        job, frames = self.draw(film_spec(), [360])
        self.assertEqual(job.call_count, 1)
        self.assertEqual({frames[0].picture, frames[0].dark, frames[0].light}, {frames[0].picture})


if __name__ == "__main__":
    unittest.main()
