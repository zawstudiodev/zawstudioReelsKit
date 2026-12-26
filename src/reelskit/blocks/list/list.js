import { ease, el, pose, reveal, spring, svg, tween } from 'motion';
import { open, read, rise, scene, words, write, writeAll } from './base.js';
import style from './list.css' with { type: 'css' };

function row(parent, text) {
  const node = el(parent, 'li.list-item');
  const mark = svg(node, 'svg', { viewBox: '0 0 24 24', class: 'list-mark' });
  svg(mark, 'circle', { cx: 12, cy: 12, r: 12 });
  const check = svg(mark, 'path', { d: 'M6.5 12.5l3.8 3.8 7.2-7.6', pathLength: 1 });
  return { mark, check, text: write(node, 'span', text) };
}

export function list(stage, options) {
  const settings = read('list', options, { length: 5, items: null, title: '' });
  const block = open(stage, style, settings);
  const [heading] = writeAll(block.content, [['h2.block-heading', settings.title]]);
  const title = heading ? words(heading) : [];
  const parent = el(block.content, 'ul.list-items');
  const items = settings.items.map((text) => row(parent, text));

  return scene(block, settings, (t, length) => {
    reveal(title, t, { at: 0.1, stagger: 0.06 });
    items.forEach(({ mark, check, text }, i) => {
      const at = 0.5 + (i * (length * 0.62 - 0.5)) / items.length;
      pose(mark, { s: spring(t, at, 2, 9) });
      check.style.strokeDashoffset = 1 - tween(t, at + 0.15, 0.35, ease.out);
      rise(text, t, at + 0.05, { by: 40 });
    });
  });
}
