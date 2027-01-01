import json
from pathlib import Path
from typing import Any

from live_support import LiveTestCase
from reelskit.motion.server import serve
from reelskit.motion.spec import MotionSpec
from reelskit.project import blocks, templates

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
WIPED = """import { createFilm, el } from 'motion';
const root = el(document.getElementById('stage'), 'section.scene');
root.style.cssText = 'background: #c1a20c; font-size: 64px; display: grid; place-content: center; gap: 40px';
el(root, 'div', 'Read me').style.color = '#000';
el(root, 'div', 'Wiped away').style.cssText = 'color: #fff; clip-path: inset(0 97% 0 0)';
createFilm({ duration: 3, scenes: [{ root, from: 0, to: 3, update: () => {} }] });
"""
LAYOUTS = """import { createFilm, el, layouts } from 'motion';
const root = el(document.getElementById('stage'), 'section.scene');
const names = ['top-bottom', 'side-by-side', 'three-rows', 'picture-in-picture'];
const frame = layouts(root, names.map((name, i) => [i, name]), { gap: 0, transition: 0.5 });
const sizes = ['width="160" height="90"', 'width="90" height="160"', 'width="100" height="100"'];
frame.slots.forEach((slot, i) => {
  const source = `<svg xmlns="http://www.w3.org/2000/svg" ${sizes[i]}></svg>`;
  el(slot.node, 'img').src = `data:image/svg+xml,${encodeURIComponent(source)}`;
});
createFilm({ duration: 4, scenes: [], always: frame.update });
"""
READ_LAYOUTS = """(times) => times.map((t) => {
  window.film.seek(t);
  const box = (node) => {
    const { x, y, width, height } = node.getBoundingClientRect();
    return [x, y, width, height].map(Math.round);
  };
  return [...document.querySelectorAll('.layout-slot')]
    .filter((node) => node.style.display !== 'none')
    .map((node) => [box(node), box(node.querySelector('img')), box(node.querySelector('.layout-text'))]);
})"""
PATHS = """async () => {
  const { draw, morph, photoView } = await import('/@reelskit/motion.js');
  document.body.innerHTML = '<svg><path id="a" d="M0 0H90V90H0Z M30 30H60V60H30Z"/>'
    + '<path id="b" d="M45 0L90 90H0Z M45 40L60 70H30Z"/></svg>';
  const [a, b] = ['a', 'b'].map((id) => document.getElementById(id));
  const from = a.getAttribute('d');
  const to = b.getAttribute('d');
  const ends = [morph(from, to, 0) === from, morph(from, to, 1) === to];
  const parts = morph(from, to, 0.5).match(/M/g).length;
  draw(a, 0);
  const hidden = a.style.strokeOpacity;
  draw(a, 1);
  const outside = [];
  for (const move of ['push', 'pull', 'left', 'right', 'up', 'down']) {
    for (let step = 0; step <= 20; step += 1) {
      for (const focus of [[0, 0], [1, 1], [0.5, 0.35]]) {
        const view = photoView(step / 20, { move, zoom: 1.6, focus, image: 1.5, box: 0.5625 });
        const inside = (value, start, size) => value >= start - 1e-9 && value <= start + size + 1e-9;
        if (!inside(focus[0], view.x, view.width) || !inside(focus[1], view.y, view.height)) {
          outside.push([move, step, focus]);
        }
      }
    }
  }
  return { ends, parts, hidden, shown: a.style.strokeOpacity, outside };
}"""


SILENT_FILM_WARNING = (
    "[WARN] the film has sound but no captions, add them with `reels captions`, --suggest-sounds lists the sounds"
)


def warnings(output: str) -> list[str]:
    return [line for line in output.splitlines() if line.startswith("[WARN]")]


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

    def test_layouts_fill_their_slots_and_keep_text_clear(self) -> None:
        page = self.open_film(LAYOUTS)
        halves, sides, rows, small = page.evaluate(READ_LAYOUTS, [0.9, 1.9, 2.9, 3.9])
        self.assertEqual([slot for slot, _, _ in halves], [[0, 288, 1080, 480], [0, 768, 1080, 480]])
        self.assertEqual([slot for slot, _, _ in sides], [[0, 288, 540, 960], [540, 288, 540, 960]])
        self.assertEqual([slot[3] for slot, _, _ in rows], [320, 320, 320])
        self.assertEqual(small[0][0], [0, 0, 1080, 1920])
        for slot, picture, text in (*halves, *sides, *rows, *small):
            self.assertEqual(picture, slot)
            self.assertGreaterEqual(text[1], 288)
            self.assertLessEqual(text[1] + text[3], 1248)

    def test_paths_and_photo_moves(self) -> None:
        result = self.open_film(EFFECTS).evaluate(PATHS)
        self.assertEqual(result, {"ends": [True, True], "parts": 2, "hidden": "0", "shown": "", "outside": []})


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
        output = self.reels("check", project, "--deep")
        self.assertIn("safe area", output)
        self.assertEqual(warnings(output), [SILENT_FILM_WARNING])
        self.reels("contrast", project)

    def test_sliver_that_a_wipe_leaves_is_not_measured(self) -> None:
        self.reels("init", "demo")
        project = self.root / "work/projects/demo"
        (project / "film/film.js").write_text(WIPED, encoding="utf-8")
        self.assertIn("1 texts have enough contrast", self.reels("contrast", project))

    def test_every_chart_is_readable(self) -> None:
        self.reels("init", "demo")
        project = self.root / "work/projects/demo"
        data = project / "film/data/results.csv"
        data.parent.mkdir()
        data.write_text("# source: Sample data\nlabel,value\nQ1,1200.5\nQ2,1509.8\nQ3,1800\n", encoding="utf-8")
        script = """import { chart, createFilm, el } from 'motion';
const stage = document.getElementById('stage');
const scenes = ['bar', 'line', 'ring', 'counter'].map((type, index) => {
  const root = el(stage, 'section.scene');
  const update = chart(root, 'data/results.csv', { type });
  return { root, from: index * 4, to: index * 4 + 4, update };
});
createFilm({ duration: 16, scenes, ready: document.fonts.ready });
"""
        (project / "film/film.js").write_text(script, encoding="utf-8")
        for name, key in (("motion.json", "duration"), ("reel.json", "duration_s")):
            path = project / "data" / name
            content = json.loads(path.read_text(encoding="utf-8")) | {key: 16}
            path.write_text(json.dumps(content), encoding="utf-8")
        output = self.reels("check", project, "--deep")
        self.assertNotIn("[WARN]", output)

    def test_first_second_of_every_template_renders(self) -> None:
        for template in templates.built_in():
            with self.subTest(template.name):
                self.reels("init", template.name, "--template", template.name)
                project = Path("work/projects") / template.name
                self.assertEqual(warnings(self.reels("check", project, "--deep")), [SILENT_FILM_WARNING])
                self.reels("contrast", project)
                self.reels("render", project, "--from", "0", "--to", "1", "--quality", "draft", "--size", "720p")
