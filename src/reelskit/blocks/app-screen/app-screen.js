import { ease, el, pose, pulse, reveal, tween, wobble } from 'motion';
import { open, read, scene, words, write } from './base.js';
import style from './app-screen.css' with { type: 'css' };

const LINES = [70, 100, 88, 100, 54];

function sampleScreen(screen) {
  const page = el(screen, 'div.app-screen-sample');
  el(page, 'div.app-screen-tile');
  for (const width of LINES) el(page, 'div.app-screen-line').style.width = `${width}%`;
  el(page, 'div.app-screen-button');
}

export function appScreen(stage, options) {
  const settings = read('app-screen', options, { length: 5, text: null, picture: '', tap: '' });
  const block = open(stage, style, settings);
  const text = words(write(block.content, 'h2.block-heading', settings.text));
  const phone = el(block.root, 'div.app-screen-phone');
  const screen = el(phone, 'div.app-screen-glass');
  if (settings.picture) el(screen, 'img').src = settings.picture;
  else sampleScreen(screen);
  const finger = settings.tap && el(screen, 'div.app-screen-finger');
  if (finger) [finger.style.left, finger.style.top] = settings.tap.map((part) => `${part * 100}%`);

  return scene(block, settings, (t, length) => {
    const shown = tween(t, 0.15, 1.1);
    const gone = tween(t, length - 0.35, 0.35, ease.in);
    const press = length * 0.5;
    reveal(text, t, { at: 0.1, stagger: 0.06 });
    pose(phone, {
      y: 1300 * (1 - shown) + 1300 * gone + wobble(t * 0.6, 5) * 10,
      rx: 24 * (1 - shown),
      ry: -10 + 10 * tween(t, 0.3, 1.6) + wobble(t * 0.5, 6) * 2,
      s: 1 - 0.02 * pulse(t, press, 0.2),
    });
    if (finger) pose(finger, { s: 1 - 0.25 * pulse(t, press, 0.2), o: tween(t, press - 0.5, 0.3) * (1 - tween(t, press + 0.5, 0.3)) });
  });
}
