"""Checks of the newer parts of ``motion.js`` in a real browser."""

from __future__ import annotations

import sys
import unittest
from typing import Any

from support import ROOT

sys.path.insert(0, str(ROOT / "scripts"))

import easing_curves

SCRIPT_LINES = {"ar": "مرحبا بكم في متجرنا", "he": "ברוכים הבאים לחנות", "hi": "हमारी दुकान में आपका स्वागत है"}
DRAW = """async ([text, parted]) => {
  const { split } = await import('/src/reelskit/motion/runtime/motion.js');
  document.body.innerHTML = '';
  const line = document.body.appendChild(document.createElement('p'));
  line.style.cssText = 'margin: 0; font-size: 56px; width: 900px';
  line.textContent = text;
  line.dir = /[\\u0590-\\u06ff]/.test(text) ? 'rtl' : 'ltr';
  if (parted) split(line);
  const found = [];
  const walk = document.createTreeWalker(line, NodeFilter.SHOW_TEXT);
  for (let node = walk.nextNode(); node; node = walk.nextNode()) {
    for (const word of node.data.matchAll(/\\S+/g)) {
      const range = document.createRange();
      range.setStart(node, word.index);
      range.setEnd(node, word.index + word[0].length);
      const { x, width } = range.getBoundingClientRect();
      found.push([word[0], x, width]);
    }
  }
  return found;
}"""


class ScriptTests(unittest.TestCase):
    def test_split_lines_look_like_the_same_lines_of_a_web_page(self) -> None:
        with easing_curves.library_page() as page:
            for language, text in SCRIPT_LINES.items():
                with self.subTest(language):
                    plain: Any = page.evaluate(DRAW, [text, False])
                    parted = page.evaluate(DRAW, [text, True])
                    self.assertEqual([word for word, _, _ in parted], text.split())
                    for before, after in zip(plain, parted, strict=True):
                        self.assertAlmostEqual(before[1], after[1], delta=2)
                        self.assertAlmostEqual(before[2], after[2], delta=2)


if __name__ == "__main__":
    unittest.main()
