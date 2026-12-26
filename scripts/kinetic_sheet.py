"""Draw docs/assets/kinetic-type.png, five moments of every kinetic text preset, with a variable font that you give."""

from __future__ import annotations

import argparse
from base64 import b64encode
from pathlib import Path

from reelskit.motion.access import RUNTIME_NAME
from reelskit.motion.server import serve
from reelskit.motion.spec import MotionSpec

ROOT = Path(__file__).resolve().parents[1]
PICTURE = ROOT / "docs/assets/kinetic-type.png"
LIBRARY = f"{RUNTIME_NAME}/motion.js"
PAGE = """<!doctype html><meta charset="utf-8"><style>
@font-face { font-family: Sheet; src: url('data:font/ttf;base64,FONT') }
* { margin: 0; box-sizing: border-box }
body { display: grid; grid: auto-flow 100px / 120px repeat(5, 1fr); gap: 12px 16px; padding: 20px 24px;
  align-items: center; background: #0d1117; color: #f0f6fc }
code { font: 600 14px ui-monospace, Consolas, Menlo, monospace; color: #9198a1 }
div { display: grid; place-items: center; height: 100px; border-radius: 8px; background: #161b22 }
p { width: max-content; font: 400 40px/1.15 Sheet; color: #ffb454 }
</style><script type="module">
import * as motion from '/LIBRARY';
const ROWS = {
  weightWave: ['Żółta łódź', [0, 0.3, 0.6, 0.9, 1.5]],
  stretch: ['Święto', [0, 0.08, 0.16, 0.3, 1.2]],
  slam: ['Mocno', [0.08, 0.16, 0.25, 0.35, 1]],
  rollingLines: ['Każda linia osobno<br>się wtacza', [0.06, 0.14, 0.22, 0.34, 1], { lean: true }],
  maskUp: ['Ósma łódź', [0.08, 0.16, 0.24, 0.36, 1], { lean: true }],
  wordSwap: ['Zrób <em></em>', [0.9, 1.2, 1.25, 1.3, 1.6], { lean: true }],
};
const moves = Object.entries(ROWS).flatMap(([name, [text, times, options]]) => {
  motion.el(document.body, 'code').textContent = name;
  return times.map((time) => {
    const line = motion.el(motion.el(document.body, 'div'), 'p', text);
    motion.fit(line, 170);
    const swap = line.querySelector('em');
    const move = swap ? motion.wordSwap(swap, ['szkic', 'film'], options) : motion[name](line, options);
    return () => move(time);
  });
});
motion.createFilm({ duration: 1, scenes: [], always: () => moves.forEach((move) => move()) });
</script>"""


def draw(font: Path) -> bytes:
    """Return the sheet as a PNG picture."""
    from playwright.sync_api import sync_playwright

    text = PAGE.replace("LIBRARY", LIBRARY).replace("FONT", b64encode(font.read_bytes()).decode())
    with serve(ROOT, MotionSpec(LIBRARY, 1)) as address, sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1240, "height": 700})
            page.goto(f"{address}/{LIBRARY}")
            page.set_content(text)
            page.wait_for_function("window.film")
            page.evaluate("film.ready.then(() => film.seek(0))")
            return bytes(page.screenshot())
        finally:
            browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("font", type=Path, help=".ttf or .otf file with the axes wght, wdth and slnt")
    PICTURE.write_bytes(draw(parser.parse_args().font))
    print(f"saved {PICTURE.relative_to(ROOT).as_posix()}")
