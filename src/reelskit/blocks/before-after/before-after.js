import { ease, el, lerp, pose, tween } from 'motion';
import { open, read, rise, scene, write } from './base.js';
import style from './before-after.css' with { type: 'css' };

const WIDTH = 1080;

function side({ root, content }, name, label, text, picture) {
  const back = el(root, `div.before-after-back.before-after-${name}`);
  if (picture) el(back, 'img').src = picture;
  const front = el(content, `div.before-after-front.before-after-${name}`);
  const texts = [write(front, 'p.before-after-label', label), write(front, 'p.block-heading', text)];
  return { back, front, texts };
}

export function beforeAfter(stage, options) {
  const settings = read('before-after', options, {
    length: 4,
    before: null,
    after: null,
    beforeLabel: 'Before',
    afterLabel: 'After',
    beforePicture: '',
    afterPicture: '',
  });
  const block = open(stage, style, settings);
  const old = side(block, 'old', settings.beforeLabel, settings.before, settings.beforePicture);
  const fresh = side(block, 'new', settings.afterLabel, settings.after, settings.afterPicture);
  const edge = el(block.root, 'div.before-after-edge');
  block.root.classList.toggle('before-after-pictures', Boolean(settings.beforePicture || settings.afterPicture));

  return scene(block, settings, (t, length) => {
    const cut = length * 0.4;
    const x = lerp(0, WIDTH, tween(t, cut, 0.8, ease.inOut));
    const { offsetLeft, offsetWidth } = block.content.parentElement;
    fresh.back.style.clipPath = `inset(0px ${WIDTH - x}px 0px 0px)`;
    fresh.front.style.clipPath = `inset(-50px ${offsetLeft + offsetWidth - x}px -50px 0px)`;
    old.front.style.clipPath = `inset(-50px 0px -50px ${x - offsetLeft}px)`;
    pose(edge, { x: x - 8, o: x < WIDTH ? tween(t, cut, 0.1) : 0 });
    pose(fresh.front, { x: 60 * (1 - tween(t, cut, 1.2)) });
    old.texts.forEach((node, i) => rise(node, t, 0.1 + i * 0.15));
  });
}
