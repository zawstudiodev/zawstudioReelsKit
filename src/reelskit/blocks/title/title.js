import { pose, reveal, tween } from 'motion';
import { open, read, rise, scene, words, write, writeAll } from './base.js';
import style from './title.css' with { type: 'css' };

export function title(stage, options) {
  const settings = read('title', options, { length: 3, text: null, above: '', below: '' });
  const block = open(stage, style, settings);
  const [above] = writeAll(block.content, [['p.block-small.title-above', settings.above]]);
  const text = words(write(block.content, 'h1.block-heading.title-text', settings.text));
  const bar = write(block.content, 'div.title-bar', '');
  const [below] = writeAll(block.content, [['p.block-small', settings.below]]);

  return scene(block, settings, (t) => {
    if (above) rise(above, t, 0.05);
    reveal(text, t, { at: 0.15, stagger: 0.07, duration: 0.7 });
    pose(bar, { sx: tween(t, 0.6, 0.8) });
    if (below) rise(below, t, 0.8);
  });
}
