import { ease, el, tween } from 'motion';
import { block, rise, words } from './base.js';

export function beforeAfterBlock(stage, settings = {}) {
  const { at = 0, duration = 4, sound = 'swipe', heading = 'What changes' } = settings;
  const { before = 'Before: slow and by hand', after = 'After: ready in minutes' } = settings;
  return block(stage, 'before-after', { at, duration, sound }, (box) => {
    const main = words(box, 'h2.block-heading', heading);
    const frame = el(box, 'div');
    frame.style.cssText = 'position: relative; width: 100%; height: 480px; border-radius: 32px; overflow: hidden';
    const [old, fresh] = [before, after].map((text) => {
      const side = words(frame, 'div.block-heading', text);
      side.style.cssText = 'position: absolute; inset: 0; display: grid; place-items: center; padding: 40px; font-size: 64px';
      return side;
    });
    old.style.background = 'color-mix(in srgb, currentColor 12%, var(--block-background))';
    fresh.style.background = 'var(--block-accent)';
    fresh.style.color = 'oklch(from var(--block-accent) clamp(0, (0.66 / l - 1) * infinity, 1) 0 0)';
    return (t) => {
      rise(main, t);
      const wiped = 100 * tween(t, 1.2, 1.2, ease.inOut);
      fresh.style.clipPath = `inset(0 ${100 - wiped}% 0 0)`;
      old.style.clipPath = `inset(0 0 0 ${wiped}%)`;
    };
  });
}
