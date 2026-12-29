import tempfile
import unittest
from pathlib import Path

from reelskit.motion import lint
from support import ROOT

UNSAFE = """
const a = Math.random();
const b = Date.now();
const c = new Date();
const d = performance.now();
setTimeout(draw, 10);
setInterval(draw, 10);
requestAnimationFrame(draw);
crypto.randomUUID();
video.play();
image.src = 'https://example.com/a.png';
node.style.transition = 'opacity 1s';
image.src = 'pictures/dance.gif';
"""


class LintTests(unittest.TestCase):
    def read(self, name: str, text: str) -> list[str]:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / name).write_text(text, encoding="utf-8")
            return lint.findings(Path(folder), Path(folder))

    def test_every_unsafe_line_is_named_with_file_and_line(self) -> None:
        found = self.read("film.js", UNSAFE)
        self.assertEqual([item.split(":")[1] for item in found], [str(line) for line in range(2, 14)])
        self.assertIn("film.js:2: unsafe in a film: Math.random()", found[0])
        self.assertIn("use random(seed) from motion.js", found[0])

    def test_styles_and_pages(self) -> None:
        self.assertEqual(
            len(self.read("style.css", "a { transition: all 0.3s; }\n@import url(https://x.io/f.css);\n")), 2
        )
        self.assertEqual(
            len(self.read("index.html", '<img src="//cdn.example.com/a.png">\n<video autoplay></video>')), 2
        )

    def test_safe_code_is_not_named(self) -> None:
        text = """
        // Math.random() in a comment
        /* Date.now()
           setTimeout() */
        const day = new Date('2026-03-01');
        svg(root, 'svg', { xmlns: 'http://www.w3.org/2000/svg' });
        const link = 'https://example.com';
        """
        self.assertEqual(self.read("film.js", text), [])
        self.assertEqual(self.read("style.css", "a { transition: none; }"), [])

    def test_a_comment_accepts_its_line_or_the_next_one(self) -> None:
        text = "a(Math.random()); // reels-allow\n// reels-allow: preview only\nDate.now();\nDate.now();\n"
        self.assertEqual([item.split(":")[1] for item in self.read("film.js", text)], ["4"])
        self.assertEqual(len(self.read("film.js", "x(); // reels-allow\nDate.now();\n")), 1)

    def test_libraries_in_the_vendor_folder_are_not_read(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "vendor").mkdir()
            (Path(folder) / "vendor" / "library.js").write_text("Date.now();\n", encoding="utf-8")
            self.assertEqual(lint.findings(Path(folder), Path(folder)), [])

    def test_examples_and_the_sample_film_are_safe(self) -> None:
        for folder in (*ROOT.glob("examples/*/film"), ROOT / "templates/project/film"):
            with self.subTest(folder):
                self.assertEqual(lint.findings(folder, ROOT), [])


if __name__ == "__main__":
    unittest.main()
