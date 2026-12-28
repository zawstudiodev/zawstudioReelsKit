import { el } from 'motion';
import { block, rise, words } from './base.js';

export function stepsBlock(stage, settings = {}) {
  const { at = 0, duration = 4, sound = 'tick', heading = 'How it works' } = settings;
  const { steps = ['Add your photos', 'Pick a look', 'Share the film'] } = settings;
  return block(stage, 'steps', { at, duration, sound }, (box) => {
    const main = words(box, 'h2.block-heading', heading);
    const rows = steps.map((step, i) => {
      const row = el(box, 'div.block-card');
      row.style.cssText = 'display: flex; align-items: center; gap: 32px; text-align: left';
      const number = words(row, 'span.block-mark', String(i + 1));
      number.style.cssText = 'flex: none; font-size: 72px; font-weight: 800';
      words(row, 'span', step);
      return row;
    });
    return (t) => {
      rise(main, t);
      rows.forEach((row, i) => rise(row, t, 0.4 + i * 0.7));
    };
  });
}
