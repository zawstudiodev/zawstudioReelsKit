"""Checks of the newer parts of ``motion.js`` in a real browser."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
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


MOVE = """async (name) => {
  const kit = await import('/src/reelskit/motion/runtime/motion.js');
  document.body.style.margin = '0';
  document.body.innerHTML = '<div id=stage style="position:relative;width:1080px;height:1920px;overflow:hidden">'
    + '<div id=sky style="position:absolute;inset:0;background:#123"></div>'
    + '<div id=title class=caption style="position:absolute;left:200px;top:900px">Title</div></div>';
  const [stage, sky, title] = ['stage', 'sky', 'title'].map((id) => document.getElementById(id));
  const move = kit.camera(stage, { keys: kit[name]({ duration: 2 }), layers: [{ node: sky, depth: 0.6 }], shake: 12 });
  const before = title.getBoundingClientRect().toJSON();
  const bare = [];
  for (let i = 0; i <= 120; i += 1) {
    move(i / 40);
    for (const [x, y] of [[1, 1], [1078, 1], [1, 1918], [1078, 1918]]) {
      const hit = document.elementFromPoint(x, y);
      if (hit !== sky) bare.push([i / 40, x, y]);
    }
  }
  return { bare, moved: sky.style.transform, still: before.x === title.getBoundingClientRect().x };
}"""


VIEWS = """async () => {
  const { viewAt } = await import('/src/reelskit/motion/runtime/scene3d.js');
  return [
    viewAt(2, { move: 'turntable', duration: 4, angle: 0 }),
    viewAt(0, { move: 'push-in' }),
    viewAt(9, { move: 'push-in' }),
    viewAt(9, { move: 'orbit' }),
  ];
}"""

TRANSITIONS = """async () => {
  const kit = await import('/src/reelskit/motion/runtime/motion.js');
  const made = (color) => {
    const canvas = Object.assign(document.createElement('canvas'), { width: 90, height: 160 });
    const pen = canvas.getContext('2d');
    pen.fillStyle = color;
    pen.fillRect(0, 0, 90, 160);
    return canvas;
  };
  const found = [];
  for (const type of kit.transitionTypes) {
    document.body.innerHTML = '<div id=box style="width:90px;height:160px"></div>';
    const draw = kit.transition(document.getElementById('box'), made('#f00'), made('#00f'), { type, duration: 1 });
    await new Promise((resolve) => setTimeout(resolve, 50));
    const canvas = document.querySelector('canvas.transition');
    const seen = [0, 0.5, 1].map((t) => {
      draw(t);
      const copy = Object.assign(document.createElement('canvas'), { width: 90, height: 160 });
      const pen = copy.getContext('2d');
      pen.drawImage(canvas, 0, 0, 90, 160);
      const all = pen.getImageData(0, 0, 90, 160).data;
      const mean = [0, 0, 0];
      for (let i = 0; i < all.length; i += 4) for (let c = 0; c < 3; c += 1) mean[c] += all[i + c];
      return mean.map((sum) => Math.round(sum / (90 * 160)));
    });
    found.push([type, ...seen]);
  }
  return found;
}"""

RIVE_MISTAKES = """async () => {
  const { rive } = await import('/src/reelskit/motion/runtime/motion.js');
  const tries = [
    { animation: 'a', stateMachine: 'b' },
    { inputs: [1, 'happy', true] },
    { animation: 'a', inputs: [[1, 'happy', true]] },
    { loop: true },
  ];
  return tries.map((options) => {
    try {
      rive(document.body, 'a.riv', options);
      return '';
    } catch (error) {
      return error.message;
    }
  });
}"""

AXES = """async () => {
  const { fontAxes } = await import('/src/reelskit/motion/runtime/motion.js');
  const data = new DataView(new ArrayBuffer(12 + 16 + 16 + 20));
  data.setUint32(0, 0x00010000);
  data.setUint16(4, 1);
  data.setUint32(12, 0x66766172);
  data.setUint32(20, 28);
  data.setUint16(32, 16);
  data.setUint16(36, 1);
  data.setUint16(38, 20);
  data.setUint32(44, 0x77676874);
  [100, 400, 900].forEach((value, i) => data.setInt32(48 + i * 4, value * 65536));
  return fontAxes(data.buffer);
}"""

KINETIC = """async () => {
  const kit = await import('/src/reelskit/motion/runtime/motion.js');
  const font = kit.variableFont('test-font.ttf');
  await font.ready;
  document.body.innerHTML = '';
  const div = () => document.body.appendChild(document.createElement('div'));
  const line = () => Object.assign(div(), { textContent: 'Zażółć gęś' });
  const made = {
    weightWave: kit.weightWave(line(), font, { width: 800 }),
    stretch: kit.stretch(line(), font, { width: 800 }),
    slam: kit.slam(line(), font, { width: 800 }),
    rollingLines: kit.rollingLines(line(), font, { width: 800 }),
    maskUp: kit.maskUp(line(), font, { width: 800 }),
    wordSwap: kit.wordSwap(line(), font, ['żółw', 'gęś'], { width: 800 }),
  };
  await new Promise((done) => setTimeout(done, 300));
  const nodes = [...document.body.children].filter((node) => node.tagName === 'DIV');
  const widest = Object.fromEntries(Object.keys(made).map((name) => [name, 0]));
  Object.values(made).forEach((seek, i) => {
    for (let t = 0; t <= 4; t += 0.05) {
      seek(t);
      const name = Object.keys(made)[i];
      widest[name] = Math.max(widest[name], nodes[i].getBoundingClientRect().width);
    }
  });
  return { widest };
}"""
REFUSE = """async () => {
  const kit = await import('/src/reelskit/motion/runtime/motion.js');
  const { loaded } = await import('/src/reelskit/motion/runtime/loading.js');
  const line = document.body.appendChild(document.createElement('div'));
  kit.stretch(line, kit.variableFont('test-font.ttf'));
  return loaded().then(() => '', (error) => error.message);
}"""
PLAIN_FONT = Path("C:/Windows/Fonts/arial.ttf")
VARIABLE_FONT = Path(os.environ.get("REELS_TEST_VARIABLE_FONT", "C:/Windows/Fonts/bahnschrift.ttf"))


class KineticTests(unittest.TestCase):
    def test_the_axes_of_a_font_are_read_from_its_file(self) -> None:
        with easing_curves.library_page() as page:
            self.assertEqual(page.evaluate(AXES), {"wght": {"min": 100, "start": 400, "max": 900}})

    @unittest.skipUnless(VARIABLE_FONT.is_file(), "needs a variable font with wght and wdth")
    def test_no_preset_grows_past_its_width(self) -> None:
        with easing_curves.library_page() as page:
            page.route("**/test-font.ttf", lambda route: route.fulfill(body=VARIABLE_FONT.read_bytes()))
            found: Any = page.evaluate(KINETIC)
            for name, width in found["widest"].items():
                with self.subTest(name):
                    self.assertGreater(width, 300)
                    self.assertLessEqual(width, 802)

    @unittest.skipUnless(PLAIN_FONT.is_file(), "needs a font without axes")
    def test_a_preset_is_refused_when_the_font_lacks_its_axis(self) -> None:
        with easing_curves.library_page() as page:
            page.route("**/test-font.ttf", lambda route: route.fulfill(body=PLAIN_FONT.read_bytes()))
            self.assertIn("has no 'wdth' axis", page.evaluate(REFUSE))


TIMELINES = """async () => {
  const { fromTimeline } = await import('/src/reelskit/motion/runtime/motion.js');
  const calls = [];
  const gsap = { pause: () => calls.push('pause'), totalTime: (t, quiet) => calls.push([t, quiet]) };
  const anime = { pause: () => calls.push('pause'), seek: (ms) => calls.push(ms) };
  fromTimeline(gsap, { at: 1 })(0.5);
  fromTimeline(gsap, { at: 1 })(2.5);
  fromTimeline(anime)(2.5);
  return calls;
}"""


class TimelineTests(unittest.TestCase):
    def test_a_timeline_is_paused_and_sought_to_the_film_time(self) -> None:
        with easing_curves.library_page() as page:
            found = page.evaluate(TIMELINES)
            self.assertEqual(found, ["pause", [0, False], "pause", [1.5, False], "pause", 2500])


class Scene3dTests(unittest.TestCase):
    def test_the_moves_are_functions_of_time_and_end_at_the_front(self) -> None:
        with easing_curves.library_page() as page:
            turn, far, near, stopped = page.evaluate(VIEWS)
            self.assertEqual(turn["spin"], 180)
            self.assertGreater(far["away"], near["away"])
            self.assertEqual(near["away"], 1)
            self.assertEqual(stopped["around"], 0)


class TransitionTests(unittest.TestCase):
    def test_every_transition_starts_and_ends_with_a_whole_side(self) -> None:
        with easing_curves.library_page() as page:
            found: Any = page.evaluate(TRANSITIONS)
            self.assertEqual(len(found), 10)
            for name, start, middle, end in found:
                with self.subTest(name):
                    self.assertEqual(start, [255, 0, 0])
                    self.assertEqual(end, [0, 0, 255])
                    self.assertNotIn(middle, ([255, 0, 0], [0, 0, 255]))


class RiveTests(unittest.TestCase):
    def test_wrong_options_are_refused_with_a_reason(self) -> None:
        with easing_curves.library_page() as page:
            found = page.evaluate(RIVE_MISTAKES)
            self.assertIn("give animation or stateMachine", found[0])
            self.assertIn("inputs must be a list", found[1])
            self.assertIn("only a state machine takes inputs", found[2])
            self.assertIn("there is no option 'loop'", found[3])


class CameraTests(unittest.TestCase):
    def test_no_move_shows_a_border_and_the_fixed_text_stays(self) -> None:
        with easing_curves.library_page() as page:
            page.set_viewport_size({"width": 1080, "height": 1920})
            for name in ("pushIn", "pullBack", "whipPan", "orbit"):
                with self.subTest(name):
                    found: Any = page.evaluate(MOVE, name)
                    self.assertEqual(found["bare"], [])
                    self.assertIn("scale(", found["moved"])
                    self.assertTrue(found["still"])


ANIMATE = """async (text) => {
  const kit = await import('/src/reelskit/motion/runtime/motion.js');
  document.body.innerHTML = '';
  const line = document.body.appendChild(document.createElement('p'));
  line.style.cssText = 'font-size: 56px; width: 900px';
  line.textContent = text;
  const words = kit.split(line, { by: 'word' });
  kit.reveal(words, 0.1, { at: 0, stagger: 0.2, rotate: 6 });
  const moved = words.map((node) => node.style.transform);
  const lefts = words.map((node) => node.parentElement.getBoundingClientRect().x);
  document.body.innerHTML = '';
  const draw = kit.captions(document.body, [{ start: 0, end: 4, text }], { style: 'karaoke' });
  draw(2);
  const fills = [...document.querySelectorAll('.word')].map((word) => {
    word.style.setProperty('--sung', 0.5);
    const inset = getComputedStyle(word, '::after').clipPath.slice('inset('.length, -1);
    const sides = [''];
    let open = 0;
    for (const sign of inset) {
      open += (sign === '(') - (sign === ')');
      if (sign === ' ' && !open) sides.push('');
      else sides[sides.length - 1] += sign;
    }
    return { text: word.textContent, from: sides[1] === '50%' ? 'left' : 'right' };
  });
  return { moved, lefts, fills };
}"""


class DirectionTests(unittest.TestCase):
    def test_reveal_and_karaoke_follow_the_reading_direction(self) -> None:
        with easing_curves.library_page() as page:
            for text, rtl in (
                ("Welcome to the shop", False),
                (SCRIPT_LINES["hi"], False),
                (SCRIPT_LINES["ar"], True),
                (SCRIPT_LINES["he"], True),
            ):
                with self.subTest(text):
                    found: Any = page.evaluate(ANIMATE, text)
                    self.assertEqual(found["lefts"], sorted(found["lefts"], reverse=rtl))
                    self.assertIn("rotate(-" if rtl else "rotate(", found["moved"][0])
                    self.assertEqual("rotate(-" in found["moved"][0], rtl)
                    self.assertNotEqual(found["moved"][0], found["moved"][-1])
                    self.assertEqual({item["from"] for item in found["fills"]}, {"right" if rtl else "left"})

    def test_a_latin_word_in_a_hebrew_line_fills_from_the_left(self) -> None:
        with easing_curves.library_page() as page:
            found: Any = page.evaluate(ANIMATE, f"{SCRIPT_LINES['he']} ZAWStudio 2026")
            fills = {item["text"]: item["from"] for item in found["fills"]}
            self.assertEqual((fills["ZAWStudio"], fills["2026"]), ("left", "left"))
            self.assertEqual(fills[SCRIPT_LINES["he"].split()[0]], "right")

    def test_a_hebrew_word_in_a_latin_line_fills_from_the_right(self) -> None:
        with easing_curves.library_page() as page:
            hebrew = SCRIPT_LINES["he"].split()[0]
            found: Any = page.evaluate(ANIMATE, f"Welcome {hebrew} 2026")
            fills = {item["text"]: item["from"] for item in found["fills"]}
            self.assertEqual((fills["Welcome"], fills[hebrew], fills["2026"]), ("left", "right", "left"))


SOUND_LOOKS = """async (style) => {
  const kit = await import('/src/reelskit/motion/runtime/motion.js');
  document.body.innerHTML = '';
  const list = [{ start: 0, end: 2, text: '[upbeat music]', kind: 'sound' }];
  kit.captions(document.body, list, { style })(1);
  const look = getComputedStyle(document.querySelector('p.caption.sound'));
  const [size, stroke] = [parseFloat(look.fontSize), parseFloat(look.webkitTextStrokeWidth)];
  return { size, visible: stroke / 2, slant: look.fontStyle, fill: look.color, edge: look.webkitTextStrokeColor };
}"""


class SoundCaptionTests(unittest.TestCase):
    def test_every_preset_shows_sounds_large_outlined_and_unlike_speech(self) -> None:
        with easing_curves.library_page() as page:
            for style in ("minimal", "karaoke", "pop", "box", "typewriter"):
                with self.subTest(style):
                    look: Any = page.evaluate(SOUND_LOOKS, style)
                    self.assertEqual(look["slant"], "italic")
                    self.assertGreaterEqual(look["size"], 48)
                    self.assertGreaterEqual(look["visible"], 2)
                    self.assertEqual((look["fill"], look["edge"]), ("rgb(255, 255, 255)", "rgb(20, 18, 15)"))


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
