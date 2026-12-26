import tempfile
import unittest
from pathlib import Path

from reelskit.motion.lint import RULES, PageReport, look_at_page
from reelskit.motion.spec import MotionSpec
from support import ROOT, touch

PAGE = "work/projects/demo/film/index.html"
UNSTABLE = """import { el } from 'motion';
import data from 'https://cdn.example.com/data.js';
const seed = Math.random();
const id = crypto.randomUUID();
const start = Date.now();
const today = new Date();
const year = new Date;
const clock = performance.now();
setTimeout(() => show(), 500);
window.setInterval(show, 100);
requestAnimationFrame(loop);
card.animate([{ opacity: 0 }], 500);
video.play();
const film = document.createElement('video');
el(stage, 'video.card');
card.style.transition = 'opacity 0.3s';
card.innerHTML = `<b style="animation: spin 2s">x</b>`;
logo.src = 'https://example.com/logo.png';
fetch('//example.com/data.json');
"""
STABLE = """import { random } from 'motion';
const note = 'Math.random() and setTimeout(a, 1) at https://example.com/shop';
const link = '<a href="https://example.com">transition</a>';
const drawing = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
const day = new Date('2026-01-01');
const later = new Date(2026, 0, 1), third = Date.UTC(2026, 0, 1);
const own = player.setTimeout(1) + my.Date() + randomUUID;
card.style.transition = 'none';
const options = { transition: 'fade', animation: 3 };
// requestAnimationFrame(loop);
"""


class LintTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def look(self, *origins: str, **files: str) -> PageReport:
        for name, content in files.items():
            touch(self.root / PAGE.replace("index.html", name.replace("_", ".")), content.encode())
        return look_at_page(MotionSpec(PAGE, 3, allow_network=origins), self.root)

    def places(self, report: PageReport) -> list[tuple[str, int, str]]:
        return [(Path(finding.file).name, finding.line, finding.rule) for finding in report.findings]


class PatternTests(LintTestCase):
    def test_every_unsafe_line_of_a_script_is_found(self) -> None:
        report = self.look(index_html="<script src='film.js'></script>", film_js=UNSTABLE)
        names = {
            2: "internet",
            3: "random",
            4: "random",
            **dict.fromkeys((5, 6, 7, 8), "clock"),
            **dict.fromkeys((9, 10), "timer"),
            11: "frame-callback",
            12: "web-animation",
            13: "playback",
            **dict.fromkeys((14, 15), "media-element"),
            **dict.fromkeys((16, 17), "script-style"),
            **dict.fromkeys((18, 19), "internet"),
        }
        self.assertEqual(self.places(report), [("film.js", line, rule) for line, rule in names.items()])
        self.assertEqual(
            str(report.findings[1]),
            "work/projects/demo/film/film.js:3: Math.random does not belong to a moment of the film, "
            "use random(seed) from motion.js",
        )

    def test_names_are_shown_without_quotes_and_spaces(self) -> None:
        script = "Math\n .random(); new  Date (); el(stage, 'video');\nnew Audio('a'); a.style.animation = b;"
        found = self.look(index_html=f"<script>{script}</script><img loading='lazy'>").findings
        self.assertEqual(
            [finding.code for finding in found],
            ["Math.random", "new Date", "<video>", "new Audio", "style.animation", "loading=lazy"],
        )

    def test_every_unsafe_line_of_a_page_and_a_style_is_found(self) -> None:
        page = """<link rel="stylesheet" href="style.css">
<link rel="stylesheet"
  href="https://fonts.example.com/css?family=Inter">
<script type="importmap">{ "imports": { "three": "https://cdn.example.com/three.js" } }</script>
<video src="clip.mp4"></video>
<img src="photo.jpg" loading="lazy">
<svg><animate attributeName="x"/></svg>
<p style="transition: opacity 1s">Text</p>
"""
        style = """@import "https://example.com/reset.css";
.a { transition: opacity var(--speed); }
.b { animation-name: spin; }
@keyframes spin { to { rotate: 1turn; } }
.c { background: url(https://example.com/a.png); }
"""
        report = self.look(index_html=page, style_css=style)
        rules = ["internet", "internet", "media-element", "lazy-loading", "moving-tag", "css-transition"]
        styles = ["internet", "css-transition", "css-animation", "css-animation", "internet"]
        self.assertEqual(
            self.places(report),
            [
                *(("index.html", line, rule) for line, rule in enumerate(rules, 3)),
                *(("style.css", line, rule) for line, rule in enumerate(styles, 1)),
            ],
        )

    def test_safe_code_gives_no_finding(self) -> None:
        style = ".a { transition: none; animation: none; --transition: 1s; } /* .b { animation: spin 1s } */"
        page = "<style>" + style + "</style><a href='https://example.com'>x</a><script src='film.js'></script>"
        self.assertEqual(self.look(index_html=page, film_js=STABLE).findings, [])

    def test_every_rule_names_a_replacement(self) -> None:
        for rule in RULES:
            with self.subTest(rule.name):
                self.assertRegex(rule.advice, r", (use|compare|draw|delete|save) ")


class FileTests(LintTestCase):
    def test_comment_allows_one_line(self) -> None:
        script = "Math.random(); // reels-ok: the same in every frame\nMath.random();"
        self.assertEqual(self.places(self.look(index_html=f"<script>{script}</script>")), [("index.html", 2, "random")])

    def test_allowed_server_is_no_finding(self) -> None:
        page = "<img src='https://a.example.com/x.png'>\n<img src='https://b.example.com/x.png'>"
        report = self.look("https://a.example.com", index_html=page)
        self.assertEqual([finding.code for finding in report.findings], ["https://b.example.com/x.png"])

    def test_only_loaded_files_are_read_and_libraries_are_named(self) -> None:
        touch(self.root / "work/projects/demo/film/vendor/three.js", b"requestAnimationFrame(loop);")
        touch(self.root / "work/projects/demo/film/unused.js", b"requestAnimationFrame(loop);")
        touch(self.root / "work/assets/logos/logo.svg", b"<svg>\n<animate/></svg>")
        page = "<script src='film.js'></script><img src='/work/assets/logos/logo.svg'>"
        report = self.look(
            index_html=page, film_js="import './scene.js';\nimport './vendor/three.js';", scene_js="a();"
        )
        folder = "work/projects/demo/film"
        self.assertEqual(
            report.files,
            ["work/assets/logos/logo.svg", f"{folder}/film.js", f"{folder}/index.html", f"{folder}/scene.js"],
        )
        self.assertEqual(report.libraries, [f"{folder}/vendor/three.js"])
        self.assertEqual(self.places(report), [("logo.svg", 2, "moving-tag")])


class RepositoryTests(unittest.TestCase):
    def test_examples_and_the_new_project_are_stable(self) -> None:
        for page in ("examples/animated-film/film/index.html", "templates/project/film/index.html"):
            with self.subTest(page):
                report = look_at_page(MotionSpec(page, 3), ROOT)
                self.assertEqual(report.findings, [])
                self.assertGreaterEqual(len(report.files), 3)
