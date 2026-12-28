import { tween } from 'motion';
import { block, rise, words } from './base.js';

export function counterBlock(stage, settings = {}) {
  const { at = 0, duration = 3, sound = 'rise', value = 1250, suffix = '+', text = 'sample customers' } = settings;
  const { lang = document.documentElement.lang || 'en' } = settings;
  const format = new Intl.NumberFormat(lang, { useGrouping: 'always', maximumFractionDigits: 0 });
  return block(stage, 'counter', { at, duration, sound }, (box) => {
    const number = words(box, 'p.block-mark', `${format.format(value)}${suffix}`);
    number.style.cssText = 'font-size: 180px; font-weight: 800; white-space: nowrap; font-variant-numeric: tabular-nums';
    const under = words(box, 'p.block-heading', text);
    under.style.fontSize = '56px';
    return (t) => {
      number.textContent = `${format.format(value * tween(t, 0.2, 1.6))}${suffix}`;
      rise(under, t, 0.4);
    };
  });
}
