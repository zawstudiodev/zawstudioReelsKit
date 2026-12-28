import { film } from './film.js';
import { ease, track, wobble } from './motion.js';

const RATE = 120;
const MARGIN = 1.002;
const STILL = { x: 0, y: 0, zoom: 1, turn: 0 };
const FIXED = '.caption, .logo, [data-fixed]';
const SHAKE_HZ = 9;

function mistake(keys, layers, shake, unknown) {
  if (unknown.length) return `there is no option '${unknown[0]}', use keys, layers, shake, seed`;
  if (!Array.isArray(keys) || !keys.length) return 'keys must be a list such as [[0, { zoom: 1 }], [4, { zoom: 1.2 }]]';
  for (const [i, [at, view]] of keys.entries()) {
    if (!Number.isFinite(at) || (i && at <= keys[i - 1][0])) return 'the times of the keys must grow';
    const wrong = Object.entries(view).find(([name, value]) => !(name in STILL) || !Number.isFinite(value));
    if (wrong) return `a key takes numbers for x, y, zoom and turn, not ${wrong[0]}: ${wrong[1]}`;
    if ((view.zoom ?? 1) <= 0) return 'zoom must be above 0';
  }
  if (!Array.isArray(layers) || !layers.length || !layers.every(({ node, depth }) => node && depth >= 0)) {
    return 'layers must be a list such as [{ node: sky, depth: 0.2 }], each depth 0 or more';
  }
  return Number.isFinite(shake) && shake >= 0 ? '' : 'shake must be a number of px, 0 or more';
}

export function cameraView(t, keys, { shake = 0, seed = 1 } = {}) {
  const view = {};
  for (const name of Object.keys(STILL)) {
    view[name] = track(
      t,
      keys.map(([at, values, curve]) => [at, values[name] ?? STILL[name], curve]),
    );
  }
  if (shake) {
    view.x += wobble(t * SHAKE_HZ, seed) * shake;
    view.y += wobble(t * SHAKE_HZ, seed + 1) * shake;
  }
  return view;
}

function place({ x, y, zoom, turn }, depth) {
  return { x: -x * depth, y: -y * depth, scale: Math.max(0.01, 1 + (zoom - 1) * depth), turn: -turn * depth };
}

export function coverScale({ x, y, turn }, width, height) {
  const angle = (turn * Math.PI) / 180;
  const [cos, sin] = [Math.cos(angle), Math.sin(angle)];
  let needed = 0;
  for (const [right, down] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) {
    const dx = (right * width) / 2 - x;
    const dy = (down * height) / 2 - y;
    needed = Math.max(needed, Math.abs(dx * cos + dy * sin) / (width / 2), Math.abs(dy * cos - dx * sin) / (height / 2));
  }
  return needed;
}

function overscan(keys, options, depth) {
  const [first, last] = [keys[0][0], keys.at(-1)[0] + (options.shake ? 60 : 0)];
  let factor = 1;
  for (let i = 0; i <= Math.ceil((last - first) * RATE); i += 1) {
    const seen = place(cameraView(first + i / RATE, keys, options), depth);
    factor = Math.max(factor, (coverScale(seen, film.width, film.height) * MARGIN) / seen.scale);
  }
  return factor;
}

export function camera(parent, { keys, layers, shake = 0, seed = 1, ...others } = {}) {
  const wrong = mistake(keys, layers, shake, Object.keys(others));
  if (wrong) throw new Error(`camera(): ${wrong}`);
  const options = { shake, seed };
  const moved = layers.map(({ node, depth, cover }, i) => {
    if (!parent.contains(node)) throw new Error('camera(): every layer must be inside the first element');
    const factor = (cover ?? i === 0) ? overscan(keys, options, depth) : 1;
    return { node, depth, factor };
  });
  return (t) => {
    const view = cameraView(t, keys, options);
    for (const { node, depth, factor } of moved) {
      if (node.matches(FIXED) || node.querySelector(FIXED)) {
        throw new Error('camera(): captions, the logo and data-fixed elements must stay outside the layers of the camera');
      }
      const { x, y, scale, turn } = place(view, depth);
      node.style.transform = `translate(${x}px, ${y}px) rotate(${turn}deg) scale(${scale * factor})`;
    }
  };
}

const timed = (at, duration, from, to, curve = ease.inOut) => [[at, from], [at + duration, to, curve]];

export const pushIn = ({ at = 0, duration = 4, zoom = 1.2 } = {}) => timed(at, duration, { zoom: 1 }, { zoom });

export const pullBack = ({ at = 0, duration = 4, zoom = 1.2 } = {}) => timed(at, duration, { zoom }, { zoom: 1 });

export const whipPan = ({ at = 0, duration = 0.5, x = 320, y = 0 } = {}) =>
  timed(at, duration, { x: 0, y: 0 }, { x, y }, ease.expoInOut);

export const orbit = ({ at = 0, duration = 4, x = 90, turn = 2, zoom = 1.12 } = {}) =>
  timed(at, duration, { x: -x, turn: -turn, zoom }, { x, turn, zoom });
