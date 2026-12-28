import { block, rise, words } from './base.js';

export function listBlock(stage, settings = {}) {
  const { at = 0, duration = 4, sound = 'pop', heading = 'Sample list' } = settings;
  const { items = ['First point', 'Second point', 'Third point'] } = settings;
  return block(stage, 'list', { at, duration, sound }, (box) => {
    const main = words(box, 'h2.block-heading', heading);
    const cards = items.map((item) => words(box, 'p.block-card', item));
    return (t) => {
      rise(main, t);
      cards.forEach((card, i) => rise(card, t, 0.4 + i * 0.4));
    };
  });
}
