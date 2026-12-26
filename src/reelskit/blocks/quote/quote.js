import { pose, reveal, spring, svg, tween } from 'motion';
import { open, read, rise, scene, words, write, writeAll } from './base.js';
import style from './quote.css' with { type: 'css' };

const MARK = 'M0 40V22C0 9 7 2 19 0l3 7c-7 2-10 6-10 12h9v21zM27 40V22C27 9 34 2 46 0l3 7c-7 2-10 6-10 12h9v21z';

export function quote(stage, options) {
  const settings = read('quote', options, { length: 4, text: null, author: '', role: '' });
  const block = open(stage, style, settings);
  const mark = svg(block.content, 'svg', { viewBox: '0 0 49 40', class: 'quote-mark' });
  svg(mark, 'path', { d: MARK });
  const text = words(write(block.content, 'blockquote.block-heading', settings.text));
  const bar = write(block.content, 'div.quote-bar', '');
  const person = writeAll(block.content, [
    ['p.quote-author', settings.author],
    ['p.block-small', settings.role],
  ]);

  return scene(block, settings, (t, length) => {
    const spoken = Math.min(length * 0.35, 1.6);
    pose(mark, { s: spring(t, 0.05, 1.6, 7) });
    reveal(text, t, { at: 0.25, stagger: spoken / text.length, duration: 0.6 });
    pose(bar, { sx: tween(t, 0.4 + spoken, 0.7) });
    person.forEach((node, i) => rise(node, t, 0.5 + spoken + i * 0.1));
  });
}
