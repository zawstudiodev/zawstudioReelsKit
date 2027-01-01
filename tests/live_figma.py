"""Imports a sample Figma frame and renders it. The answers of Figma are made here, so no network is used."""

from __future__ import annotations

import contextlib
import io
import json
import os
import unittest
import unittest.mock as mock
from typing import Any

from live_support import LiveTestCase, run, shown_colors
from reelskit.cli.app import main
from reelskit.integrations import figma

RED, GREEN, BLACK, WHITE = (255, 0, 0), (0, 128, 0), (0, 0, 0), (255, 255, 255)
SHAPE_SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" width="300" height="300">'
    b'<rect width="300" height="300" fill="red"/></svg>'
)
TITLE_BOX = (200, 1400, 600, 160)
LOW_BOX = (200, 1150, 600, 200)


def bounds(x: float, y: float, width: float, height: float) -> dict[str, float]:
    return {"x": x, "y": y, "width": width, "height": height}


def paint(red: float, green: float, blue: float) -> list[dict[str, Any]]:
    return [{"type": "SOLID", "color": {"r": red, "g": green, "b": blue, "a": 1}}]


FRAME = {
    "id": "1:1",
    "name": "Offer",
    "type": "FRAME",
    "absoluteBoundingBox": bounds(0, 0, 1080, 1920),
    "fills": paint(0, 0, 0),
    "children": [
        {"id": "1:2", "name": "Shape", "type": "VECTOR", "absoluteBoundingBox": bounds(200, 300, 300, 300)},
        {
            "id": "1:3",
            "name": "Photo",
            "type": "RECTANGLE",
            "absoluteBoundingBox": bounds(200, 800, 300, 300),
            "fills": [{"type": "IMAGE", "imageRef": "x"}],
        },
        {
            "id": "1:4",
            "name": "Title",
            "type": "TEXT",
            "characters": "HHHH",
            "absoluteBoundingBox": bounds(*TITLE_BOX),
            "fills": paint(1, 1, 1),
            "style": {"fontFamily": "Test", "fontWeight": 400, "fontSize": 120},
        },
        {
            "id": "1:5",
            "name": "Note",
            "type": "TEXT",
            "characters": "HHHH",
            "absoluteBoundingBox": bounds(*LOW_BOX),
            "fills": paint(1, 1, 1),
            "style": {"fontFamily": "Test", "fontWeight": 400, "fontSize": 60, "textAlignVertical": "BOTTOM"},
        },
    ],
}


class FigmaFilmTests(LiveTestCase):
    def import_frame(self) -> None:
        photo = self.root / "photo.png"
        source = "color=c=#008000:s=300x300,format=rgb24"
        run("ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", source, "-frames:v", "1", photo)
        pictures = {"shape": SHAPE_SVG, "photo": photo.read_bytes()}

        def answer(url: str, token: object = None) -> bytes:
            if "/images/" in url:
                node, name = ("1:2", "shape") if "format=svg" in url else ("1:3", "photo")
                return json.dumps({"images": {node: f"https://cdn.example/{name}"}}).encode()
            if url.startswith(figma.API):
                document = {"children": [{"type": "CANVAS", "name": "Page", "children": [FRAME]}]}
                return json.dumps({"document": document}).encode()
            return pictures[url.rsplit("/", 1)[-1]]

        arguments = ["import", "figma", "https://www.figma.com/design/AbC123/Sample", "--frame", "Offer"]
        arguments += ["--project", "work/projects/offer"]
        output = io.StringIO()
        with (
            contextlib.chdir(self.root),
            contextlib.redirect_stdout(output),
            contextlib.redirect_stderr(output),
            mock.patch.object(figma, "download", answer),
            mock.patch.dict(os.environ, {"REELS_FIGMA_TOKEN": "x" * 16}),
        ):
            self.assertEqual(main(arguments), 0, output.getvalue())

    def test_sample_frame_becomes_a_film_where_the_layers_enter_one_after_another(self) -> None:
        self.font()
        self.import_frame()
        project = self.root / "work/projects/offer"
        scene = json.loads((project / "data/figma-offer.json").read_text(encoding="utf-8"))
        self.assertEqual([layer["kind"] for layer in scene["layers"]], ["svg", "png", "text", "text"])
        options = ("--from", "0", "--to", "1.5", "--quality", "draft", "--size", "720p", "--workers", "1")
        film = self.root / "offer.mp4"
        self.reels("render", project, *options, "--out", film)

        shape, photo = (350, 450), (350, 950)
        early_shape, early_photo = shown_colors(film, 0.1, (shape, photo))
        self.assertGreater(early_shape[0], 100, early_shape)
        self.assert_near(early_photo, BLACK)
        for point, expected in zip(shown_colors(film, 1.4, (shape, photo)), (RED, GREEN), strict=True):
            self.assert_near(point, expected)
        left, top, width, height = TITLE_BOX
        inside = [(x, y) for x in range(left, left + width, 4) for y in range(top, top + height, 4)]
        self.assertGreater(sum(min(color) > 200 for color in shown_colors(film, 1.4, inside)), 100)
        self.assertLess(max(map(max, shown_colors(film, 0.1, inside))), 30)
        left, top, width, height = LOW_BOX
        halves = [
            [(x, y) for x in range(left, left + width, 4) for y in range(start, start + height // 2, 4)]
            for start in (top, top + height // 2)
        ]
        upper, lower = (sum(min(color) > 200 for color in shown_colors(film, 1.4, half)) for half in halves)
        self.assertEqual(upper, 0)
        self.assertGreater(lower, 20)

    def assert_near(self, shown: tuple[int, ...], expected: tuple[int, ...]) -> None:
        self.assertLess(max(abs(a - b) for a, b in zip(shown, expected, strict=True)), 30, (shown, expected))


if __name__ == "__main__":
    unittest.main()
