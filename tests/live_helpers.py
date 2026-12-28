import json
from typing import Any

from live_support import LiveTestCase
from reelskit.motion.server import serve
from reelskit.motion.spec import MotionSpec
from reelskit.project import blocks

PAGE = "work/projects/demo/film/index.html"
EFFECTS = """import { createFilm, device, el, glow, look, meshGradient, particles, surface } from 'motion';
const stage = document.getElementById('stage');
const root = el(stage, 'section.scene');
const card = el(root, 'div', 'Sample');
card.style.cssText = 'position:absolute;left:150px;top:500px;width:600px;height:400px;font-size:90px;color:#fff';
surface(card, 'glass');
glow(card, '#2fb8ff');
const steps = [
  meshGradient(root, ['#10123a', '#2a1650'], { seed: 3 }),
  particles(root, { preset: 'confetti', count: 80 }),
  particles(root, { preset: 'snow', count: 80 }),
  device(root, { type: 'browser', screen: el(root, 'div', 'Sample'), url: 'example.com', width: 600 }),
  look(stage, { grain: 0.15, leak: 'warm', vignette: 0.2, halation: 0.1 }),
];
createFilm({ duration: 3, scenes: [{ root, from: 0, to: 3, update: (t) => steps.forEach((step) => step(t)) }] });
"""
CHARTS = """import { chart, createFilm, el } from 'motion';
const root = el(document.getElementById('stage'), 'section.scene');
const steps = ['en', 'pl'].flatMap((lang) =>
  ['bar', 'line', 'ring', 'counter'].map((type) => chart(root, 'data/results.csv', { type, lang })),
);
createFilm({ duration: 3, scenes: [{ root, from: 0, to: 3, update: (t) => steps.forEach((step) => step(t)) }] });
"""


class HelperTests(LiveTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.reels("init", "demo")
        self.film = self.root / "work/projects/demo/film"

    def open_film(self, script: str) -> Any:
        from playwright.sync_api import sync_playwright

        (self.film / "film.js").write_text(script, encoding="utf-8")
        base = self.enterContext(serve(self.root, MotionSpec(PAGE, 3)))
        browser = self.enterContext(sync_playwright()).chromium.launch()
        self.addCleanup(browser.close)
        page = browser.new_page(viewport={"width": 1080, "height": 1920})
        page.goto(f"{base}/{PAGE}")
        page.evaluate("window.film.ready")
        return page

    def test_effects_draw_the_same_picture_at_the_same_time(self) -> None:
        page = self.open_film(EFFECTS)

        def picture(moment: float) -> bytes:
            page.evaluate("moment => window.film.seek(moment)", moment)
            return bytes(page.screenshot())

        first, other = picture(1.0), picture(2.2)
        self.assertNotEqual(first, other)
        self.assertEqual(picture(1.0), first)

    def test_charts_end_on_the_numbers_of_the_file(self) -> None:
        data = self.film / "data/results.csv"
        data.parent.mkdir()
        data.write_text("# source: Sample data\nlabel,value\nQ1,1200.5\nQ2,1509.8\n", encoding="utf-8")
        page = self.open_film(CHARTS)
        page.evaluate("window.film.seek(2.9)")
        text = page.evaluate("document.getElementById('stage').textContent")
        for expected in ("1,509.8", "1\u00a0509,8", "Sample data"):
            self.assertIn(expected, text)

    def test_chart_without_a_source_warns(self) -> None:
        data = self.film / "data/results.csv"
        data.parent.mkdir()
        data.write_text("label,value\nQ1,1\n", encoding="utf-8")
        (self.film / "film.js").write_text(CHARTS, encoding="utf-8")
        output = self.reels("frames", "work/projects/demo", "--at", "1")
        self.assertIn("source", output)
        self.assertIn("[WARN]", output)


class CatalogueTests(LiveTestCase):
    def test_every_block_stays_in_the_safe_area_of_a_new_project(self) -> None:
        self.reels("init", "demo")
        project = self.root / "work/projects/demo"
        imports, scenes = [], []
        for index, block in enumerate(blocks.catalogue()):
            self.reels("blocks", "add", block.name, project)
            imports.append(f"import {{ {block.function} }} from './blocks/{block.name}.js';")
            scenes.append(f"{block.function}(stage, {{ at: {index * 3}, duration: 3 }})")
        seconds = 3 * len(scenes)
        script = "\n".join(
            [
                "import { createFilm } from 'motion';",
                *imports,
                "const stage = document.getElementById('stage');",
                f"createFilm({{ duration: {seconds}, scenes: [{', '.join(scenes)}], ready: document.fonts.ready }});",
            ]
        )
        (project / "film/film.js").write_text(script, encoding="utf-8")
        for name, key in (("motion.json", "duration"), ("reel.json", "duration_s")):
            path = project / "data" / name
            content = json.loads(path.read_text(encoding="utf-8")) | {key: seconds}
            path.write_text(json.dumps(content), encoding="utf-8")
        self.assertIn("safe area", self.reels("check", project, "--deep"))
