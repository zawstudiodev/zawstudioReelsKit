import { el, lerp, pose, reveal, tween } from 'motion';
import { open, read, rise, scene, words, write, writeAll } from './base.js';
import style from './counter.css' with { type: 'css' };

export function counter(stage, options) {
  const known = { length: 4, value: null, label: null, start: 0, before: '', after: '', source: '', locale: 'en-US' };
  const settings = read('counter', options, known);
  const { value, start, locale } = settings;
  const digits = `${value}`.split('.')[1]?.length ?? 0;
  const format = new Intl.NumberFormat(locale, { minimumFractionDigits: digits, maximumFractionDigits: digits });
  const show = (number) => `${settings.before}${format.format(number)}${settings.after}`;
  const block = open(stage, style, settings);
  const number = write(block.content, 'p.block-line.block-heading.counter-number', show(value));
  const track = el(block.content, 'div.counter-track');
  const bar = el(track, 'div.counter-bar');
  const label = words(write(block.content, 'p.counter-label', settings.label));
  const [source] = writeAll(block.content, [['p.block-small', settings.source]]);

  return scene(block, settings, (t, length) => {
    const part = tween(t, 0.2, Math.min(length * 0.5, 2));
    number.textContent = show(part < 1 ? lerp(start, value, part) : value);
    rise(number, t, 0, { by: 80 });
    pose(bar, { sx: part });
    reveal(label, t, { at: 0.45, stagger: 0.05 });
    if (source) rise(source, t, 1);
  });
}
