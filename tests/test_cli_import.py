import contextlib
import io
import json
import os
import tempfile
import unittest
import unittest.mock as mock
from pathlib import Path
from typing import Any

import support  # noqa: F401
from reelskit.cli.app import main
from reelskit.integrations import figma
from reelskit.project import design_import, theme

TOKEN = "figd_0123456789abcdef"
LINK = "https://www.figma.com/design/AbC123/Sample"
SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1920" viewBox="0 0 1080 1920">'
    '<g id="Frame"><rect id="Back" width="1080" height="1920"/>'
    '<text id="Title" font-family="Sample Sans" font-size="80" x="100" y="100">Hi</text></g></svg>'
)


def box(x: float, y: float, width: float, height: float) -> dict[str, float]:
    return {"x": x, "y": y, "width": width, "height": height}


def solid(red: float) -> list[dict[str, Any]]:
    return [{"type": "SOLID", "color": {"r": red, "g": 0, "b": 0, "a": 1}}]


FRAME = {
    "id": "1:1",
    "name": "Offer",
    "type": "FRAME",
    "absoluteBoundingBox": box(10, 20, 1080, 1920),
    "fills": solid(0),
    "children": [
        {"id": "1:2", "name": "Shape", "type": "VECTOR", "absoluteBoundingBox": box(110, 420, 300, 200)},
        {
            "id": "1:3",
            "name": "Photo",
            "type": "RECTANGLE",
            "absoluteBoundingBox": box(110, 720, 300, 300),
            "fills": [{"type": "IMAGE", "imageRef": "x"}],
        },
        {
            "id": "1:4",
            "name": "Title",
            "type": "TEXT",
            "characters": "Sample offer",
            "absoluteBoundingBox": box(110, 1820, 600, 100),
            "fills": solid(1),
            "style": {"fontFamily": "Sample Sans", "fontWeight": 700, "fontSize": 80},
            "styles": {"fill": "s1", "text": "s2"},
        },
    ],
}
FILE = {
    "document": {"children": [{"type": "CANVAS", "name": "Page", "children": [FRAME]}]},
    "styles": {"s1": {"name": "brand/red", "styleType": "FILL"}, "s2": {"name": "Head", "styleType": "TEXT"}},
}


def answer(url: str, token: str | None = None) -> bytes:
    if "/images/" in url:
        ids = ("1%3A2", "1%3A3")
        found = {node.replace("%3A", ":"): f"https://cdn.example/{node}" for node in ids if node in url}
        return json.dumps({"images": found}).encode()
    if url.startswith(figma.API):
        return json.dumps(FILE).encode()
    assert token is None
    return b"<svg/>"


class ImportTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(self.root)
        fonts = self.root / "work" / "assets" / "fonts"
        fonts.mkdir(parents=True)
        (fonts / "SampleSans-Bold.ttf").write_bytes(b"font")
        self.project = self.root / "work" / "projects" / "offer"

    def run_import(self, *args: str) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["import", "figma", *args, "--project", str(self.project)])
        return code, out.getvalue() + err.getvalue()

    def read(self, *parts: str) -> Any:
        return json.loads(self.root.joinpath(*parts).read_text(encoding="utf-8"))

    def test_link_becomes_layers_theme_and_manifest_entries(self) -> None:
        with mock.patch.object(figma, "download", answer), mock.patch.dict(os.environ, {"REELS_FIGMA_TOKEN": TOKEN}):
            code, output = self.run_import(LINK, "--frame", "Offer")
        self.assertEqual(code, 0, output)
        scene = self.read("work", "projects", "offer", "data", "figma-offer.json")
        self.assertEqual([layer["kind"] for layer in scene["layers"]], ["svg", "png", "text"])
        self.assertEqual((scene["layers"][0]["x"], scene["layers"][0]["y"]), (100, 400))
        self.assertEqual(scene["layers"][2]["text"], "Sample offer")
        self.assertIn("leaves the safe area", output)
        self.assertNotIn("not 1080", output)
        self.assertNotIn(TOKEN, output)
        records = self.read("work", "assets", "manifest.json")["assets"]
        self.assertEqual({record["source"] for record in records}, {LINK})
        self.assertEqual(len(records), 2)
        self.assertEqual(
            self.read("work", "projects", "offer", "data", "motion.json")["page"],
            "work/projects/offer/film/figma-offer.html",
        )
        found = theme.read(self.root / "work" / "assets" / "brand" / "theme.json")
        self.assertEqual({token.name for token in found.tokens}, {"color.brand-red", "font.Head", "size.Head"})

    def test_link_without_a_token_stops_before_the_network(self) -> None:
        with mock.patch.object(figma, "download", self.fail), mock.patch.dict(os.environ, {}, clear=True):
            code, output = self.run_import(LINK, "--frame", "Offer")
        self.assertNotEqual(code, 0)
        self.assertIn("REELS_FIGMA_TOKEN", output)

    def test_svg_file_needs_no_token_and_keeps_text(self) -> None:
        (self.root / "offer.svg").write_text(SVG, encoding="utf-8")
        with mock.patch.object(figma, "download", self.fail):
            code, output = self.run_import("offer.svg")
        self.assertEqual(code, 0, output)
        layers = self.read("work", "projects", "offer", "data", "figma-offer.json")["layers"]
        self.assertEqual([layer["name"] for layer in layers], ["Back", "Title"])
        text = (self.project / "film" / "figma-offer" / layers[1]["file"]).read_text(encoding="utf-8")
        self.assertIn(">Hi</text>", text)
        self.assertIn("work/assets/fonts", output)
        self.assertIn("safe area", output)
        code, output = self.run_import("offer.svg")
        self.assertIn("--replace", output)
        self.assertNotEqual(code, 0)

    def test_italic_text_takes_only_an_italic_font(self) -> None:
        fonts = self.root / "work" / "assets" / "fonts"
        self.assertIsNone(design_import.find_font(self.root, "Sample Sans", 700, italic=True))
        for name in ("SampleSans-BoldItalic.ttf", "Other-Italic-VariableFont_wght.ttf"):
            (fonts / name).write_bytes(b"font")
        for family, weight, expected in (("Sample Sans", 700, "SampleSans-BoldItalic.ttf"), ("Other", 300, None)):
            found = design_import.find_font(self.root, family, weight, italic=True)
            self.assertEqual(found and found.name, expected or "Other-Italic-VariableFont_wght.ttf")
        self.assertIsNone(design_import.find_font(self.root, "Other", 300))

    def test_text_keeps_weight_decoration_and_vertical_alignment(self) -> None:
        children: Any = FRAME["children"]
        title = children[2]
        style = title["style"] | {"textDecoration": "UNDERLINE", "textAlignVertical": "BOTTOM"}
        frame = FRAME | {"children": [title | {"style": style}]}
        imported = design_import.from_figma(frame, self.root, lambda ids, kind: {})
        kept = imported.frame.layers[0].style
        self.assertEqual((kept["fontWeight"], kept["textDecoration"]), ("700", "underline"))
        self.assertEqual((kept["justifyContent"], kept["height"]), ("flex-end", "100px"))
        slanted = frame | {"children": [title | {"style": style | {"italic": True}}]}
        imported = design_import.from_figma(slanted, self.root, lambda ids, kind: {i: b"<svg/>" for i in ids})
        self.assertEqual(imported.frame.layers[0].kind, "svg")

    def test_italic_text_of_an_svg_says_when_the_italic_font_is_missing(self) -> None:
        italic = SVG.replace('font-size="80"', 'font-size="80" font-style="italic" font-weight="700"')
        (self.root / "offer.svg").write_text(italic, encoding="utf-8")
        code, output = self.run_import("offer.svg")
        self.assertEqual(code, 0, output)
        self.assertIn("italic font of Sample Sans", output)

    def test_other_size_and_other_links(self) -> None:
        self.assertIn("not 1080", design_import.size_warnings(1000, 1000)[0])
        with self.assertRaises(ValueError):
            figma.file_key("https://example.com/design/x")


if __name__ == "__main__":
    unittest.main()
