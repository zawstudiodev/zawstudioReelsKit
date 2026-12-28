import { block, rise, words } from './base.js';

export function quoteBlock(stage, settings = {}) {
  const { at = 0, duration = 4, sound = 'swipe' } = settings;
  const { quote = 'This is a sample quote. Put your own words here.', author = 'Sample author' } = settings;
  return block(stage, 'quote', { at, duration, sound }, (box) => {
    const mark = words(box, 'div.block-mark', '\u201c');
    mark.style.cssText = 'font: 700 240px/0.8 Georgia, serif; height: 140px';
    const said = words(box, 'p.block-heading', quote);
    said.style.fontSize = '64px';
    const by = words(box, 'p.block-text', author);
    return (t) => {
      rise(mark, t);
      rise(said, t, 0.2);
      rise(by, t, 0.8);
    };
  });
}
