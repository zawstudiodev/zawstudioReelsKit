import { along, createFilm, draw, ease, morph, pose, svg, svgFile, tween } from 'motion';

const PIN =
  'M200 350c-58-82-98-134-98-192a98 98 0 1 1 196 0c0 58-40 110-98 192zm0-236a44 44 0 1 0 0 88 44 44 0 0 0 0-88z';

const { node: drawing, part } = await svgFile(document.querySelector('.logo'), '../../assets/brand/regatta.svg');
await document.fonts.load("100px 'Archivo Black'");

const [sun, wave] = ['sun', 'wave'].map(part);
const boat = ['hull', 'main-sail', 'front-sail'].map(part);
const [name, place] = document.querySelectorAll('.title');
const route = svg(drawing, 'path', { d: 'M-140 60C0 -30 100 20 200 -20S460 -60 560 20', fill: 'none' });
const gull = svg(drawing, 'path', { class: 'gull', d: 'M0 8q12-14 22 0 10-14 22 0' });

function open(t) {
  draw(wave, tween(t, 0, 0.9, ease.inOutCubic), tween(t, 2.6, 0.5, ease.inCubic));
  [...boat, sun].forEach((shape, i) => {
    draw(shape, tween(t, 0.2 + i * 0.15, 1, ease.inOutCubic));
    shape.style.fillOpacity = tween(t, 1.1 + i * 0.12, 0.5);
  });
  along(route, gull, tween(t, 1.2, 2, ease.inOutSine));
}

function leave(t) {
  for (const shape of boat) pose(shape, { x: 520 * tween(t, 2.5, 0.6, ease.inCubic) });
  morph(sun, PIN, tween(t, 2.8, 0.8, ease.inOutCubic));
}

function write(t) {
  const [shown, gone, next] = [tween(t, 1.3, 0.5, ease.outCubic), tween(t, 2.6, 0.3), tween(t, 3.3, 0.5, ease.outCubic)];
  pose(name, { y: 60 * (1 - shown) - 60 * gone, o: shown - gone });
  pose(place, { y: 60 * (1 - next), o: next });
}

createFilm({ duration: 5, scenes: [], always: (t) => [open, leave, write].forEach((step) => step(t)) });
