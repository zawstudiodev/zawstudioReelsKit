from __future__ import annotations

import contextlib
import json
import tempfile
import unittest
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.film import contrast
from reelskit.film.spec import FilmSpec
from support import FONT, film_spec, scene, tiny_font, touch

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz "


def line(**changes: Any) -> dict[str, Any]:
    return scene(**{"y": 900, "size": 100} | changes)


def color(name: str) -> bytes:
    return bytes.fromhex(name.removeprefix("#"))


def draw(spec: FilmSpec, frame: int) -> bytes:
    """Draw the letters of every visible text as bars of 20 px with gaps of 20 px, in place of ffmpeg."""
    width, height = spec.size
    rows = [color(spec.background) * width] * height
    for block in (block for item in spec.scenes for block in item.blocks if frame in block.frames(spec.fps)):
        row = bytearray(rows[0])
        for x in range(100, width - 100, 40):
            row[x * 3 : (x + 20) * 3] = color(block.color) * 20
        rows[block.top : block.top + block.height] = [bytes(row)] * block.height
    return b"".join(rows)


class MeasureTextsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        touch(self.root / FONT, tiny_font(LETTERS, (0, *[600] * len(LETTERS))))
        self.drawn: list[tuple[FilmSpec, list[int]]] = []
        self.enterContext(mock.patch.object(contrast, "raw_stills", self.stills))

    @contextlib.contextmanager
    def stills(self, spec: FilmSpec, _: Path, frames: Sequence[int]) -> Iterator[Iterator[bytes]]:
        self.drawn.append((spec, list(frames)))
        yield (draw(spec, frame) for frame in frames)

    def film(self, *scenes: dict[str, Any], **changes: Any) -> FilmSpec:
        return film_spec(**{"duration_s": 4, "scenes": list(scenes)} | changes)

    def test_every_text_has_its_scene_its_contrast_and_its_limit(self) -> None:
        blocks = [
            {"text": "Order today", "y": 600, "size": 100, "color": "#FFFFFF"},
            {"text": "Small", "y": 900, "size": 60, "color": "#444444"},
        ]
        film = self.film(line(text="Hello", end=1, color="#777777"), scene(start=1, texts=blocks, text=""))
        texts, unseen = contrast.measure_texts(film, self.root)
        found = [(str(text), text.needed, text.passes) for text in texts]
        expected = [('scene 1 "Hello"', 3, True), ('scene 2 "Order today"', 3, True), ('scene 2 "Small"', 4.5, False)]
        self.assertEqual((found, unseen), (expected, []))
        self.assertEqual([text.worst.letters for text in texts], [(119,) * 3, (255,) * 3, (68,) * 3])
        self.assertEqual(texts[2].plate, "box behind it with `boxes`")

    def test_only_the_letters_change_their_color(self) -> None:
        box = {"x": 130, "y": 850, "w": 500, "h": 200, "color": "#112233"}
        blocks = [{"text": "Order", "y": 600, "size": 90, "color": "#FF0000"}]
        film = self.film(line(boxes=[box], color="#00FF00", end=1), scene(start=1, text="", texts=blocks))
        contrast.measure_texts(film, self.root)
        self.assertEqual(self.drawn[0][0], film)
        colors = [[block.color for item in spec.scenes for block in item.blocks] for spec, _ in self.drawn]
        self.assertEqual(colors, [["#00FF00", "#FF0000"], ["#FFFFFF"] * 2, ["#000000"] * 2])
        self.assertEqual({spec.scenes[0].boxes for spec, _ in self.drawn}, {film.scenes[0].boxes})

    def test_moments_follow_a_grid_and_a_short_text_has_its_own(self) -> None:
        film = self.film(line(end=1), line(start=2.02, end=2.2))
        texts, _ = contrast.measure_texts(film, self.root)
        self.assertEqual({tuple(frames) for _, frames in self.drawn}, {(0, 8, 15, 23, 63)})
        self.assertEqual([len(text.readings) for text in texts], [4, 1])

    def test_captions_are_measured_and_named(self) -> None:
        spans = ((0, 2, "Hello"), (2, 4, "Order"))
        captions = [{"start": start, "end": end, "text": text} for start, end, text in spans]
        touch(self.root / "captions.json", json.dumps({"captions": captions}).encode())
        film = self.film(line(end=4), captions={"file": "captions.json", "size": 60, "color": "#222222"})
        texts, _ = contrast.measure_texts(film, self.root)
        self.assertEqual([text.scene for text in texts], ["scene 1", "caption 1", "caption 2"])
        self.assertEqual([text.passes for text in texts], [True, False, False])
        self.assertEqual(texts[1].plate, "box behind it with `box_color`")

    def test_text_that_nobody_can_see_is_listed(self) -> None:
        with mock.patch(f"{__name__}.draw", side_effect=lambda spec, _: bytes(spec.size[0] * spec.size[1] * 3)):
            self.assertEqual(contrast.measure_texts(self.film(line()), self.root), ([], ['scene 1 "A"']))

    def test_bold_font_is_large_text_earlier(self) -> None:
        for weight, needed in ((400, 4.5), (700, 3)):
            touch(self.root / FONT, tiny_font(LETTERS, (0, *[600] * len(LETTERS)), weight))
            with self.subTest(weight=weight):
                texts, _ = contrast.measure_texts(self.film(line(text="Hello", size=60)), self.root)
                self.assertEqual([text.needed for text in texts], [needed])


if __name__ == "__main__":
    unittest.main()
