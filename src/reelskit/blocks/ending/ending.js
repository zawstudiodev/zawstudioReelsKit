import { el, pose, pulse, reveal, spring } from 'motion';
import { open, read, rise, scene, words, write, writeAll } from './base.js';
import style from './ending.css' with { type: 'css' };

function logoOf(parent, picture) {
  const logo = el(parent, 'div.ending-logo');
  if (picture) logo.style.backgroundImage = `url("${new URL(picture, document.baseURI)}")`;
  if (getComputedStyle(logo).backgroundImage !== 'none') return logo;
  logo.remove();
  return null;
}

export function ending(stage, options) {
  const settings = read('ending', options, { length: 3, text: null, action: '', address: '', logo: '' });
  const block = open(stage, style, settings);
  const logo = logoOf(block.content, settings.logo);
  const text = words(write(block.content, 'h2.block-heading.ending-text', settings.text));
  const [button] = writeAll(block.content, [['p.ending-action', settings.action]]);
  const [address] = writeAll(block.content, [['p.block-small', settings.address]]);

  return scene(block, settings, (t) => {
    if (logo) pose(logo, { s: spring(t, 0, 1.6, 7) });
    reveal(text, t, { at: 0.15, stagger: 0.07, duration: 0.7 });
    if (button) pose(button, { s: spring(t, 0.6, 1.8, 8) * (1 + 0.05 * pulse(t, 1.5, 0.25)) });
    if (address) rise(address, t, 0.85);
  }, { leaves: false });
}
