import { spring } from 'motion';
import { block, rise, words } from './base.js';

export function endingBlock(stage, settings = {}) {
  const { at = 0, duration = 3, sound = 'success', heading = 'Try it today' } = settings;
  const { action = 'example.com', text = 'Sample ending' } = settings;
  return block(stage, 'ending', { at, duration, sound }, (box) => {
    const main = words(box, 'h2.block-heading', heading);
    const button = words(box, 'p.block-card', action);
    button.style.cssText =
      'width: auto; font-weight: 800; background: var(--block-accent); ' +
      'color: oklch(from var(--block-accent) clamp(0, (0.66 / l - 1) * infinity, 1) 0 0)';
    const under = words(box, 'p.block-text', text);
    return (t) => {
      rise(main, t);
      button.style.scale = spring(t, 0.4);
      rise(under, t, 0.8);
    };
  });
}
