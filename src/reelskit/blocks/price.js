import { spring } from 'motion';
import { block, rise, words } from './base.js';

export function priceBlock(stage, settings = {}) {
  const { at = 0, duration = 3, sound = 'bell', heading = 'Sample offer' } = settings;
  const { price = '49 EUR', old = '79 EUR', text = 'Sample price, until Sunday' } = settings;
  return block(stage, 'price', { at, duration, sound }, (box) => {
    const main = words(box, 'h2.block-heading', heading);
    const was = words(box, 'p.block-text', old);
    was.style.textDecoration = 'line-through';
    const now = words(box, 'p.block-mark', price);
    now.style.cssText = 'font-size: 160px; font-weight: 800; white-space: nowrap';
    const note = words(box, 'p.block-text', text);
    return (t) => {
      rise(main, t);
      rise(was, t, 0.2);
      now.style.scale = spring(t, 0.5);
      rise(note, t, 0.9);
    };
  });
}
