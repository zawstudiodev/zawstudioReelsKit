import { ease, el, pose, reveal, spring, tween } from 'motion';
import { open, read, rise, scene, words, write, writeAll } from './base.js';
import style from './price.css' with { type: 'css' };

export function price(stage, options) {
  const settings = read('price', options, { length: 4, name: null, price: null, oldPrice: '', note: '' });
  const block = open(stage, style, settings);
  const name = words(write(block.content, 'h2.block-heading', settings.name));
  const [old] = writeAll(block.content, [['p.price-old', settings.oldPrice]]);
  const strike = old && el(old, 'span.price-strike');
  const tag = write(block.content, 'div.block-line.block-heading.price-tag', settings.price);
  const [note] = writeAll(block.content, [['p.block-small', settings.note]]);

  return scene(block, settings, (t, length) => {
    const at = old ? Math.min(length * 0.35, 1.4) : 0.6;
    reveal(name, t, { at: 0.1, stagger: 0.06 });
    if (old) rise(old, t, 0.4);
    if (old) pose(strike, { sx: tween(t, at - 0.3, 0.3, ease.inOut), rz: -4 });
    pose(tag, { s: spring(t, at, 1.8, 8), rz: -3 });
    if (note) rise(note, t, at + 0.45);
  });
}
