import { clamp, el, lerp, pose, reveal, spring, tween } from 'motion';
import { open, read, rise, scene, words, write, writeAll } from './base.js';
import style from './steps.css' with { type: 'css' };

const WAITING = 0.35;

function row(parent, text, i) {
  const node = el(parent, 'li.steps-item');
  const number = el(node, 'span.steps-number');
  const fill = el(number, 'span.steps-fill');
  number.append(i + 1);
  return { number, fill, text: write(node, 'span.steps-text', text), line: el(node, 'span.steps-line') };
}

export function steps(stage, options) {
  const settings = read('steps', options, { length: 6, items: null, title: '' });
  const block = open(stage, style, settings);
  const [heading] = writeAll(block.content, [['h2.block-heading', settings.title]]);
  const title = heading ? words(heading) : [];
  const parent = el(block.content, 'ol.steps-items');
  const items = settings.items.map((text, i) => row(parent, text, i));

  return scene(block, settings, (t, length) => {
    const turn = (length * 0.85 - 0.7) / items.length;
    reveal(title, t, { at: 0.1, stagger: 0.06 });
    items.forEach(({ number, fill, text, line }, i) => {
      const at = 0.7 + i * turn;
      rise(number, t, 0.3 + i * 0.08);
      pose(fill, { s: clamp(spring(t, at, 1.6, 9), 0, 1.1) });
      number.classList.toggle('steps-done', t >= at + 0.05);
      pose(line, { sy: clamp((t - at - 0.2) / (turn - 0.2)) });
      pose(text, { x: 40 * (1 - tween(t, 0.3 + i * 0.08, 0.6)), o: lerp(WAITING, 1, tween(t, at, 0.4)) * tween(t, 0.3 + i * 0.08, 0.6) });
    });
  });
}
