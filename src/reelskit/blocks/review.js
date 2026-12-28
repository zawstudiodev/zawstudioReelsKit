import { el, spring, svg } from 'motion';
import { block, rise, words } from './base.js';

const STAR = 'M50 5L61 38H95L68 59L78 93L50 73L22 93L32 59L5 38H39Z';

export function reviewBlock(stage, settings = {}) {
  const { at = 0, duration = 4, sound = 'sparkle', stars = 5 } = settings;
  const { text = 'Sample review: it does what it says.', author = 'Sample customer' } = settings;
  return block(stage, 'review', { at, duration, sound }, (box) => {
    const row = el(box, 'div');
    row.style.cssText = 'display: flex; gap: 16px';
    const marks = Array.from({ length: 5 }, (_, i) => {
      const drawing = svg(row, 'svg', { viewBox: '0 0 100 100', width: 96, height: 96 });
      svg(drawing, 'path', { d: STAR, fill: i < stars ? 'var(--block-accent)' : 'currentColor', opacity: i < stars ? 1 : 0.2 });
      return drawing;
    });
    const said = words(box, 'p.block-card', text);
    const by = words(box, 'p.block-text', author);
    return (t) => {
      marks.forEach((mark, i) => {
        mark.style.scale = spring(t, 0.1 + i * 0.12);
      });
      rise(said, t, 0.7);
      rise(by, t, 1);
    };
  });
}
