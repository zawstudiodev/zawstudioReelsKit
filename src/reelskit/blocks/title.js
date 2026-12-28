import { block, rise, words } from './base.js';

export function titleBlock(stage, settings = {}) {
  const { at = 0, duration = 3, sound = 'whoosh', heading = 'Sample title', text = 'A short line under it' } = settings;
  return block(stage, 'title', { at, duration, sound }, (box) => {
    const main = words(box, 'h1.block-heading', heading);
    const line = words(box, 'div.block-line', '');
    line.style.cssText = 'width: 240px; height: 12px; background: var(--block-accent)';
    const under = words(box, 'p.block-text', text);
    return (t) => {
      rise(main, t);
      rise(line, t, 0.2);
      rise(under, t, 0.35);
    };
  });
}
